# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""BOQ import from a spreadsheet, server side.

A line-for-line port of the browser importer's rules (frontend/src/utils/boqImport.js), so a file
read on the server is understood exactly as the BOQ Import screen understands it, and the result
feeds the same api.boq.import_rows:

	read_rows        a File (.xlsx / .csv / .tsv) -> rows (lists of cell values)
	detect_columns   rows -> {header_row, mapping}: which column holds group, code, description...
	plan_import      rows + mapping + what the BOQ already has -> what each row becomes
	default_decisions / build_payload   the plan + decisions -> import_rows' payload
	plan_file        a File name -> all of the above, against the site's units and a BOQ

Keep the two in step: a rule changed in boqImport.js changes here too (tests/test_boq_import.py
mirrors the screen's cases). Everything but read_rows / plan_file is pure.
"""

import math
import re

import frappe
from frappe import _

# ---------------------------------------------------------------- columns

FIELDS = [
	{
		"key": "group",
		"words": ["group", "section", "trade", "work head", "head", "category", "chapter", "group name"],
	},
	{
		"key": "code",
		"words": ["code", "item code", "item no", "sl no", "s no", "sr no", "no", "ref", "ref no", "boq ref"],
	},
	{
		"key": "description",
		"words": [
			"description",
			"item description",
			"description of work",
			"particulars",
			"specification",
			"item",
			"details",
			"work",
		],
	},
	{"key": "unit", "words": ["unit", "units", "uom", "unit of measure", "unit of measurement"]},
	{"key": "qty", "words": ["qty", "quantity", "qnty", "planned qty", "quantities"]},
	{"key": "rate", "words": ["rate", "unit rate", "unit price", "price", "rate per unit"]},
	{"key": "amount", "words": ["amount", "total", "value", "total amount", "cost"]},
	{"key": "costHead", "words": ["cost head", "cost type", "type"]},
]

_CURRENCY_IN_HEADER = re.compile(r"\((rs|inr|₹|rs\.)\)|in (rs|inr)|₹|rs\.")
_NON_WORD = re.compile(r"[^a-z0-9]+")


def norm_header(value) -> str:
	text = str(value if value is not None else "").lower()
	text = _CURRENCY_IN_HEADER.sub(" ", text)
	return _NON_WORD.sub(" ", text).strip()


_FIELD_WORDS = [(f["key"], [norm_header(w) for w in f["words"]]) for f in FIELDS]


def detect_columns(rows: list[list]) -> dict:
	"""The header row (within the first 15 rows) and which column holds what:
	{"header_row": int (-1 if none), "mapping": {field key: column index}}."""
	best = {"header_row": -1, "mapping": {}, "score": 0}
	for r in range(min(len(rows), 15)):
		scored = []
		for c, cell in enumerate(rows[r] or []):
			h = norm_header(cell)
			if not h:
				continue
			for key, words in _FIELD_WORDS:
				s = 0
				if h in words:
					s = 3
				elif any(len(w) > 2 and (h.startswith(w + " ") or h.endswith(" " + w)) for w in words):
					s = 2
				if s:
					scored.append((c, key, s))
		scored.sort(key=lambda x: -x[2])  # stable, like Array.sort in V8
		mapping, used_cols, score = {}, set(), 0
		for c, key, s in scored:
			if key in mapping or c in used_cols:
				continue
			mapping[key] = c
			used_cols.add(c)
			score += s
		if "description" in mapping and len(mapping) >= 2 and score > best["score"]:
			best = {"header_row": r, "mapping": mapping, "score": score}
	return {"header_row": best["header_row"], "mapping": best["mapping"]}


# ---------------------------------------------------------------- units


def unit_key(value) -> str:
	text = str(value if value is not None else "").lower().replace("²", "2").replace("³", "3")
	return re.sub(r"[\s.]", "", text)


# Spellings common in Excel BOQs, mapped to an ERPNext UOM master name. A match is only a
# SUGGESTION ("MT" can mean metric tonne or metre); feet units and lump sum have no live UOM.
UNIT_ALIASES = {
	"sqm": "Square Meter",
	"sqmt": "Square Meter",
	"sqmtr": "Square Meter",
	"m2": "Square Meter",
	"squaremetre": "Square Meter",
	"squaremeter": "Square Meter",
	"squaremetres": "Square Meter",
	"cum": "Cubic Meter",
	"cumt": "Cubic Meter",
	"m3": "Cubic Meter",
	"cubicmetre": "Cubic Meter",
	"cubicmeter": "Cubic Meter",
	"cubicmetres": "Cubic Meter",
	"rmt": "Meter",
	"rm": "Meter",
	"runningmetre": "Meter",
	"runningmeter": "Meter",
	"no": "Nos",
	"number": "Nos",
	"numbers": "Nos",
	"each": "Nos",
	"ea": "Nos",
	"nr": "Nos",
	"pcs": "Nos",
	"pc": "Nos",
	"pieces": "Nos",
	"kgs": "Kg",
	"kilogram": "Kg",
	"kilograms": "Kg",
	"mt": "Tonne",
	"tonne": "Tonne",
	"tonnes": "Tonne",
	"tons": "Tonne",
	"t": "Tonne",
	"ltr": "Litre",
	"ltrs": "Litre",
	"litre": "Litre",
	"liter": "Litre",
	"litres": "Litre",
	"l": "Litre",
	"sets": "Set",
	"pairs": "Pair",
	"days": "Day",
	"hr": "Hour",
	"hrs": "Hour",
	"hours": "Hour",
	"bag": "Bag",
	"bags": "Bag",
}


def match_unit(raw, known: list[str]) -> dict:
	"""exact (used as is), alias (a known unit's common spelling: used once agreed), unknown, missing."""
	text = _str(raw)
	if not text:
		return {"status": "missing", "raw": ""}
	k = unit_key(text)
	exact = next((u for u in known if u.lower() == text.lower()), None) or next(
		(u for u in known if unit_key(u) == k), None
	)
	if exact:
		return {"status": "exact", "raw": text, "value": exact}
	alias = UNIT_ALIASES.get(k)
	if alias and alias in known:
		return {"status": "alias", "raw": text, "suggestion": alias}
	return {"status": "unknown", "raw": text}


# ---------------------------------------------------------------- planning

COST_HEADS = ["Material", "Labour", "Equipment", "Subcontract", "Preliminaries", "Other"]
TOTAL_ROW = re.compile(
	r"^(sub[\s-]?total|grand\s+total|total|carried\s+(over|forward)|brought\s+forward)\b", re.I
)
NAN = float("nan")


def _str(value) -> str:
	return "" if value is None else str(value).strip()


def _isnan(n) -> bool:
	return isinstance(n, float) and math.isnan(n)


def to_number(value):
	"""A number from a cell: a number, or text like "1,25,000.50" or "₹ 450". None = empty,
	NaN = not a number."""
	if isinstance(value, bool):
		return NAN
	if isinstance(value, int | float):
		return float(value) if math.isfinite(value) else NAN
	s = re.sub(r"₹|rs\.?|inr", "", _str(value), flags=re.I)
	s = re.sub(r"[,\s]", "", s)
	if not s or s == "-":
		return None
	try:
		n = float(s)
	except ValueError:
		return NAN
	return n if math.isfinite(n) else NAN


def _fmt(n) -> str:
	return str(int(n)) if float(n).is_integer() else str(n)


def plan_import(rows: list[list], detected: dict, ctx: dict | None = None) -> dict:
	"""What each row becomes, as the BOQ Import screen decides it. Groups come from a Group column
	when the file has one; otherwise a row with a description and nothing else is a group heading.
	Total rows are skipped. Nothing is changed here.

	ctx: {units: [known UOM names], groups: [{id, code, name}] of the BOQ, codes: [item codes in the
	BOQ], defaultGroup: "General"}."""
	ctx = ctx or {}
	header_row = detected.get("header_row", -1)
	mapping = detected.get("mapping") or {}

	def has(k):
		return mapping.get(k) not in (None, "")

	def cell(r, k):
		if not has(k):
			return ""
		i = mapping[k]
		return r[i] if i < len(r) else ""

	known = ctx.get("units") or []
	existing = ctx.get("groups") or []
	taken_codes = {str(c).lower() for c in ctx.get("codes") or []}
	seen_codes = set()
	groups, items, skipped = [], [], []
	current = None

	def group_for(name, code):
		nm = name or ctx.get("defaultGroup") or "General"
		# By NAME only: a file's codes are local to it.
		ex = next((g for g in existing if (g.get("name") or "").strip().lower() == nm.lower()), None)
		key = f"existing:{ex['id']}" if ex else f"new:{nm.lower()}"
		g = next((x for x in groups if x["key"] == key), None)
		if not g:
			g = {
				"key": key,
				"name": ex["name"] if ex else nm,
				"code": ex.get("code") if ex else (code or ""),
				"existingId": ex["id"] if ex else None,
				"rowNo": None,
			}
			groups.append(g)
		return g

	for i in range(header_row + 1, len(rows)):
		r = rows[i] or []
		row_no = i + 1
		description = _str(cell(r, "description"))
		code = _str(cell(r, "code"))
		unit_raw = _str(cell(r, "unit"))
		group_cell = _str(cell(r, "group"))
		qty = to_number(cell(r, "qty"))
		rate = to_number(cell(r, "rate"))
		amount = to_number(cell(r, "amount"))
		if (
			not description
			and not code
			and not unit_raw
			and not group_cell
			and qty is None
			and rate is None
			and amount is None
		):
			continue
		if TOTAL_ROW.search(description) and qty is None and rate is None:
			skipped.append({"rowNo": row_no, "reason": _("A total row, not a line of work")})
			continue
		if has("group"):
			if group_cell:
				current = group_for(group_cell, "")
		elif description and not unit_raw and qty is None and rate is None and amount is None:
			current = group_for(description, code)
			if current["rowNo"] is None:
				current["rowNo"] = row_no
			continue
		if not description:
			skipped.append({"rowNo": row_no, "reason": _("No description")})
			continue
		if not current:
			current = group_for("", "")

		notes = []
		q, rt = qty, rate
		amount_only = qty is None and rate is None and amount is not None and not _isnan(amount)
		if amount_only:
			q, rt = 1.0, amount
			notes.append(_("Amount only: imported as 1 x the amount"))
		if _isnan(q):
			notes.append(_('Quantity "{0}" is not a number: imported as 0').format(_str(cell(r, "qty"))))
			q = 0.0
		if _isnan(rt):
			notes.append(_('Rate "{0}" is not a number: imported as 0').format(_str(cell(r, "rate"))))
			rt = 0.0
		if q is None:
			notes.append(_("No quantity: imported as 0"))
			q = 0.0
		if rt is None:
			notes.append(_("No rate: imported as 0"))
			rt = 0.0
		if (
			not amount_only
			and amount is not None
			and not _isnan(amount)
			and q
			and rt
			and abs(q * rt - amount) > max(1, abs(amount) * 0.005)
		):
			notes.append(_("The amount in the file is not quantity x rate; quantity x rate is used"))

		item_code = code
		if item_code and (item_code.lower() in taken_codes or item_code.lower() in seen_codes):
			notes.append(_("Code {0} is already used: a new one is given").format(item_code))
			item_code = ""
		if item_code:
			seen_codes.add(item_code.lower())

		cost_head = ""
		ch = _str(cell(r, "costHead"))
		if ch:
			cost_head = next((h for h in COST_HEADS if h.lower() == ch.lower()), "")
			if not cost_head:
				notes.append(
					_('Cost head "{0}" is not one of {1}: left blank').format(ch, ", ".join(COST_HEADS))
				)

		items.append(
			{
				"rowNo": row_no,
				"groupKey": current["key"],
				"code": item_code,
				"description": description,
				"unit": match_unit(unit_raw or ("LS" if amount_only else ""), known),
				"qty": q,
				"rate": rt,
				"amount": round(q * rt * 100) / 100,
				"costHead": cost_head,
				"notes": notes,
			}
		)

	unit_map, missing_unit = {}, 0
	for it in items:
		if it["unit"]["status"] == "missing":
			missing_unit += 1
		if it["unit"]["status"] not in ("alias", "unknown"):
			continue
		k = it["unit"]["raw"].lower()
		e = unit_map.setdefault(
			k,
			{
				"raw": it["unit"]["raw"],
				"status": it["unit"]["status"],
				"suggestion": it["unit"].get("suggestion"),
				"count": 0,
			},
		)
		e["count"] += 1
	counts = {}
	for it in items:
		counts[it["groupKey"]] = counts.get(it["groupKey"], 0) + 1
	return {
		"items": items,
		"skipped": skipped,
		"groups": [{**g, "count": counts[g["key"]]} for g in groups if counts.get(g["key"])],
		"units": list(unit_map.values()),
		"missingUnit": missing_unit,
	}


def default_decisions(plan: dict) -> dict:
	"""The screen's default answer to each question the plan raises: map a known spelling, create an
	unknown unit, and give a line with no unit "Nos"."""
	units = {}
	for u in plan["units"]:
		units[u["raw"].lower()] = (
			{"action": "map", "value": u["suggestion"]}
			if u.get("suggestion")
			else {"action": "create", "value": u["raw"]}
		)
	return {"units": units, "missingUnit": {"action": "set", "value": "Nos"}}


def build_payload(plan: dict, decisions: dict) -> dict:
	"""The plan with the decisions applied: import_rows' payload (units to create, groups, items)."""
	new_units, out, skipped = {}, [], 0
	for it in plan["items"]:
		unit = None
		status = it["unit"]["status"]
		if status == "exact":
			unit = it["unit"]["value"]
		elif status == "missing":
			missing = decisions.get("missingUnit") or {}
			unit = missing.get("value") if missing.get("action") == "set" else None
		else:
			d = (decisions.get("units") or {}).get(it["unit"]["raw"].lower()) or {}
			if d.get("action") == "create":
				unit = it["unit"]["raw"]
				new_units[unit.lower()] = unit
			elif d.get("action") == "map":
				unit = d.get("value") or None
		if not unit:
			skipped += 1
			continue
		out.append(
			{
				"groupKey": it["groupKey"],
				"code": it["code"],
				"description": it["description"],
				"unit": unit,
				"plannedQty": it["qty"],
				"rate": it["rate"],
				"costHead": it["costHead"],
			}
		)
	used = {x["groupKey"] for x in out}
	return {
		"units": list(new_units.values()),
		"groups": [
			{"key": g["key"], "existingId": g["existingId"], "code": g["code"], "name": g["name"]}
			for g in plan["groups"]
			if g["key"] in used
		],
		"items": out,
		"skippedByChoice": skipped,
	}


# ---------------------------------------------------------------- reading (frappe)

SPREADSHEET_EXTENSIONS = ("xlsx", "xlsm", "csv", "tsv")


def read_rows(file_name: str) -> list[list]:
	"""The rows of an uploaded File (by its name), first sheet for a workbook. The caller checks
	the person may read the File."""
	from frappe.utils.csvutils import read_csv_content
	from frappe.utils.xlsxutils import read_xlsx_file_from_attached_file

	file_doc = frappe.get_doc("File", file_name)
	ext = (file_doc.file_name or file_doc.file_url or "").rsplit(".", 1)[-1].lower()
	if ext == "xls":
		frappe.throw(_("Old .xls files cannot be read. Save it as .xlsx or .csv."))
	if ext not in SPREADSHEET_EXTENSIONS:
		frappe.throw(_("{0} is not a spreadsheet (.xlsx or .csv).").format(file_doc.file_name))
	content = file_doc.get_content()
	if ext in ("xlsx", "xlsm"):
		rows = read_xlsx_file_from_attached_file(fcontent=content) or []
	else:
		if isinstance(content, bytes):
			content = content.decode("utf-8-sig", errors="replace")
		rows = read_csv_content(content, delimiter="\t" if ext == "tsv" else None) or []
	rows = [[("" if v is None else v) for v in row] for row in rows]
	while rows and all(_str(v) == "" for v in rows[-1]):
		rows.pop()
	return rows


def plan_file(file_name: str, boq: str | None = None) -> dict:
	"""Read and plan a spreadsheet against the site's units (and an existing BOQ's groups and codes):
	{detected, plan, decisions, payload, totals}."""
	rows = read_rows(file_name)
	detected = detect_columns(rows)
	if detected["header_row"] < 0:
		frappe.throw(
			_(
				"Could not find the header row: the sheet needs a Description column and at least one of Unit, Quantity, Rate or Amount."
			)
		)
	ctx = {"units": frappe.get_all("UOM", pluck="name"), "groups": [], "codes": []}
	if boq:
		ctx["groups"] = [
			{"id": g.name, "code": g.code, "name": g.group_name}
			for g in frappe.get_all("BOQ Group", filters={"boq": boq}, fields=["name", "code", "group_name"])
		]
		ctx["codes"] = frappe.get_all("BOQ Item", filters={"boq": boq}, pluck="code")
	plan = plan_import(rows, detected, ctx)
	decisions = default_decisions(plan)
	payload = build_payload(plan, decisions)
	return {
		"detected": detected,
		"plan": plan,
		"decisions": decisions,
		"payload": payload,
		"total": round(sum(i["plannedQty"] * i["rate"] for i in payload["items"]), 2),
	}

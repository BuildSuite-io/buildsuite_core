# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Backend for the SPA command palette (⌘K).

RECORDS reuse the SAME permission-safe search the Desk omnibar uses —
`frappe.utils.global_search.search` (the `__global_search` full-text index), which filters to the
doctypes the user can read AND per-document `has_permission()`. So the palette can never read a
record out of a doctype the user can't open. Ahead of it, a document id or title typed in full or in
part ("PUR-ORD-2026-00012", "00012", a supplier's name) is matched with a name / title LIKE over
the app's record doctypes, read through frappe.get_list (the user's own permissions): the full-text
index splits a hyphenated id into words and only holds records synced since its last run.

DOCTYPES let a query name a doctype ("journal entry") and jump to its records via the generic
records browser (/records/<doctype>) — the universal fallback for any doctype the SPA has no
bespoke view for. Both are permission-gated; the frontend routes an app doctype's record to its
bespoke view and anything else to the generic view.
"""

import frappe
from frappe.utils.global_search import search as _global_search

# Framework / meta doctypes that are never useful as palette results.
_NOISE_DOCTYPES = {
	"DocType",
	"DocField",
	"DocPerm",
	"Custom DocPerm",
	"Custom Field",
	"Property Setter",
	"Client Script",
	"Server Script",
	"Report",
	"Workflow",
	"Workflow State",
	"Workflow Action Master",
	"Role",
	"Module Def",
	"Page",
	"Web Page",
	"Print Format",
	"Web Form",
	"Dashboard Chart",
	"Notification",
}

# App doctypes that already appear as their own (nicely-routed) palette "place" client-side — so
# the generic doctype-name search skips them and only offers the OTHER doctypes (Journal Entry,
# GL Entry, …). List ONLY doctypes with a real place in frontend/src/data/search.js PLACES; one
# without (Supplier, Stock Entry) must stay out so a name search can reach its generic list.
_COVERED_DOCTYPES = {
	"Project",
	"Work Package",
	"Task",
	"Task Progress Entry",
	"Stage Planning",
	"Scope Change Order",
	"BOQ",
	"Assembly",
	"Estimate Template",
	"Construction Rate Master",
	"Tender",
	"Quotation",
	"Material Request",
	"Request for Quotation",
	"Supplier Quotation",
	"Purchase Order",
	"Purchase Receipt",
	"Item",
	"Subcontractor Work Order",
	"Measurement Book",
	"Subcontractor Manpower Entry",
	"Subcontractor Bill",
	"Employee",
	"Crew",
	"Field Attendance",
	"Machinery",
	"Machinery Usage",
	"Customer",
	"Client Bill",
	"Sales Invoice",
	"Purchase Invoice",
	"Payment Entry",
	"Petty Cash Request",
	"Expense Entry",
}


@frappe.whitelist()
def global_search(text: str, limit: int = 12):
	"""Permission-safe record matches for the palette. Returns [{doctype, name, title}], most
	relevant first; [] for a query under 2 chars. Any readable doctype (minus framework noise) —
	the frontend routes app doctypes to their bespoke view and the rest to the generic view."""
	text = (text or "").strip()
	limit = max(1, min(int(limit or 12), 25))
	if len(text) < 2:
		return []
	# Document ids first: the full-text index tokenises a hyphenated id ("PUR-ORD-2026-00012") into
	# words, so an id search ranks every PO of the year alike, and a record saved since the last
	# index sync isn't there at all. A permission-checked name / title LIKE finds both.
	id_hits, title_hits = _name_matches(text, limit)
	out = []
	seen = set()

	def add(doctype, name, title):
		key = (doctype, name)
		if key in seen or len(out) >= limit:
			return
		seen.add(key)
		out.append({"doctype": doctype, "name": name, "title": title or name})

	for row in id_hits + title_hits:
		add(row["doctype"], row["name"], row["title"])
	if len(out) < limit:
		for row in _global_search(text, 0, max(limit * 3, 30)) or []:
			if row.get("doctype") in _NOISE_DOCTYPES:
				continue
			add(row.get("doctype"), row.get("name"), row.get("title"))
	return out


# Rows per doctype for the name / title match: enough to fill the palette from one doctype when
# the id is specific, few enough that a broad query doesn't scan big tables for nothing.
_NAME_MATCH_PER_DOCTYPE = 5


def _name_match_doctypes():
	"""The record doctypes the palette covers: those with their own place plus the enrolled ones."""
	return sorted(_COVERED_DOCTYPES | set(_GLOBAL_SEARCH_DOCTYPES))


def _name_matches(text: str, limit: int):
	"""Records whose id (name) or title field contains `text`, read with the user's own permissions
	(frappe.get_list) from each covered doctype they can read. Returns (id_hits, title_hits): id
	hits ranked exact, then prefix, then contains; title-only hits after them."""
	needle = text.lower()
	like = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
	id_hits, title_hits = [], []
	for dt in _name_match_doctypes():
		try:
			if not frappe.has_permission(dt, "read"):
				continue
			meta = frappe.get_meta(dt)
		except frappe.DoesNotExistError:
			# A doctype not installed on this site (an optional ERPNext module).
			frappe.clear_messages()
			continue
		title_field = meta.title_field if meta.title_field and meta.has_field(meta.title_field) else None
		fields = ["name"] + ([title_field] if title_field else [])
		or_filters = {"name": ["like", like]}
		if title_field:
			or_filters[title_field] = ["like", like]
		rows = frappe.get_list(
			dt,
			fields=fields,
			or_filters=or_filters,
			order_by="modified desc",
			limit=_NAME_MATCH_PER_DOCTYPE,
		)
		for row in rows:
			name = str(row.name)
			title = row.get(title_field) if title_field else None
			hit = {"doctype": dt, "name": name, "title": title or name}
			lowered = name.lower()
			if needle in lowered:
				hit["rank"] = 0 if lowered == needle else 1 if lowered.startswith(needle) else 2
				id_hits.append(hit)
			else:
				title_hits.append(hit)
	id_hits.sort(key=lambda h: (h["rank"], h["name"]))
	for hit in id_hits:
		hit.pop("rank")
	return id_hits[:limit], title_hits[:limit]


@frappe.whitelist()
def search_doctypes(text: str, limit: int = 6):
	"""DocTypes whose name matches `text` and the user can read — palette "places" that open the
	doctype's generic list (/records/<doctype>). Excludes the app doctypes that already have their
	own place, framework noise, child tables and singles. Returns [{doctype, label}]."""
	text = (text or "").strip()
	limit = max(1, min(int(limit or 6), 12))
	if len(text) < 2:
		return []
	candidates = frappe.get_all(
		"DocType",
		filters={"istable": 0, "issingle": 0, "name": ["like", f"%{text}%"]},
		pluck="name",
		limit=60,
	)
	matched = [
		dt
		for dt in candidates
		if dt not in _NOISE_DOCTYPES and dt not in _COVERED_DOCTYPES and frappe.has_permission(dt, "read")
	]
	# Prefix matches first, then alphabetical.
	matched.sort(key=lambda d: (not d.lower().startswith(text.lower()), d))
	return [{"doctype": d, "label": d} for d in matched[:limit]]


@frappe.whitelist()
def command_palette(text: str, limit: int = 12):
	"""One round trip for the palette: name-matched doctypes (generic-list places) + content-matched
	records. Places (app lists + reports) are computed client-side; these are the backend parts."""
	return {
		"doctypes": search_doctypes(text, 6),
		"records": global_search(text, limit),
	}


# App record doctypes to enrol in the global-search index so their records are findable by content
# in the palette (Frappe only searches doctypes listed in Global Search Settings). The ERPNext
# defaults already cover Customer/Supplier/Sales Invoice/etc.; these are the app + finance ones
# that aren't. Add here to widen what a content search can find.
_GLOBAL_SEARCH_DOCTYPES = (
	"Project",
	"Work Package",
	"Task",
	"Stage Planning",
	"Scope Change Order",
	"BOQ",
	"Assembly",
	"Estimate Template",
	"Construction Rate Master",
	"Tender",
	"Quotation",
	"Material Request",
	"Request for Quotation",
	"Supplier Quotation",
	"Purchase Order",
	"Purchase Receipt",
	"Subcontractor Work Order",
	"Measurement Book",
	"Subcontractor Manpower Entry",
	"Subcontractor Bill",
	"Client Bill",
	"Field Attendance",
	"Machinery",
	"Machinery Usage",
	"Crew",
	"Purchase Invoice",
	"Journal Entry",
	"Payment Entry",
	"Petty Cash Request",
	"Expense Entry",
)


def sync_global_search_doctypes():
	"""Enrol the app's record doctypes in Global Search Settings so the palette can find their
	records by content. Idempotent — adds only the missing ones and enqueues a one-time background
	reindex of just those (so a migrate is never blocked and configured doctypes aren't reprocessed)."""
	valid_dts = set(frappe.get_all("DocType", pluck="name"))
	gss = frappe.get_single("Global Search Settings")
	existing = {r.document_type for r in gss.allowed_in_global_search}
	added = []
	for dt in _GLOBAL_SEARCH_DOCTYPES:
		if dt in existing or dt not in valid_dts:
			continue
		gss.append("allowed_in_global_search", {"document_type": dt})
		added.append(dt)
	# Global Search Settings is a shared framework Single. On some builds it carries rows for
	# doctypes that aren't installed here (e.g. Blog Post / Newsletter): its controller validate()
	# calls frappe.get_meta() on every row, which raises on a missing doctype and would abort the
	# whole migrate. Drop those dangling rows we don't own so the save (ours or anyone's) succeeds.
	keep = [r for r in gss.allowed_in_global_search if r.document_type in valid_dts]
	pruned = len(gss.allowed_in_global_search) - len(keep)
	if not added and not pruned:
		return []
	if pruned:
		gss.set("allowed_in_global_search", [{"document_type": r.document_type} for r in keep])
	gss.flags.ignore_permissions = True
	gss.save()
	# Existing records aren't in the index until reindexed; do it off the migrate in the background.
	if added:
		frappe.enqueue(
			"buildsuite_core.api.search.rebuild_global_search", doctypes=added, queue="long", timeout=1800
		)
	return added


def rebuild_global_search(doctypes):
	"""(Re)build the global-search index for each doctype. Enqueued by sync_global_search_doctypes;
	safe to call directly to reindex on demand."""
	from frappe.utils.global_search import rebuild_for_doctype

	for dt in doctypes or []:
		try:
			rebuild_for_doctype(dt)
			frappe.db.commit()
		except Exception:
			frappe.log_error(title=f"BuildSuite: global search reindex failed for {dt}"[:140])

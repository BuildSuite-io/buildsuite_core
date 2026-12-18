# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Review: the decisions waiting on the signed-in person, in one inbox (prototype V3, S484).

Seven kinds: material requests, stage plans, scope changes, estimates (BOQ), measurement books,
expenses and petty cash. Each kind is gated the way Core already gates it, never by a role list of
our own:

	mr, stage   the workflow transitions open to the user (Frappe's get_transitions: role, the
	            project-team condition, self-approval), from "Pending Approval"
	sco, boq    BOQ_APPROVE_ROLES (what api.sco / api.boq enforce)
	mb          write permission on the Measurement Book (what certify_measurement_book checks)
	expense,    PETTY_CASH_DISBURSE_ROLES (what api.expense_entry / api.petty_cash enforce)
	petty

Decisions go through the existing endpoints (workflow.apply_action, approve_sco, approve_boq,
certify_measurement_book, submit_expense, reject_stage_planning, reject_sco). "Send back" always
takes a reason: it is a Comment on the record ("Sent back: ...") and a to-do for the person who
raised it. Material requests are then Rejected and estimates return to Draft; measurement books and
expenses have no submitted state, so a sent-back one stays out of Review until it is edited again.
Petty cash is listed but paid in Core (paying needs an account). The send-back endpoints live with
each kind (api.material_request, api.boq, api.subcontract, api.expense_entry; utils.send_back).

Checks ("Review checked") are the prototype's rules, computed for the items on the page only. The
nav badge uses get_review_count, a cached count with no checks.

Installed apps add kinds of their own through the `buildsuite_review_kinds` hook (SDK 1.15, see
buildsuite_core/sdk/review.py): only document types governed by an active workflow, gated and
decided exactly like mr and stage (the workflow's transitions, the workflow bridge).
"""

import json
from urllib.parse import quote

import frappe
from frappe import _
from frappe.model.workflow import get_workflow_name
from frappe.utils import add_days, cint, date_diff, flt, fmt_money, formatdate, get_fullname, getdate, nowdate
from frappe.utils.caching import request_cache

from buildsuite_core.permissions.setup import BOQ_APPROVE_ROLES, PETTY_CASH_DISBURSE_ROLES
from buildsuite_core.utils.send_back import (
	PREFIX,
	held_since_send_back,
	record_send_back,
	require_reason,
	todo_for,
)
from buildsuite_core.utils.workflow_review import (
	decision_actions,
	my_review_states,
	review_states,
	state_field,
)

KINDS = ("mr", "stage", "sco", "boq", "mb", "expense", "petty")
PAGE_LIMIT = 50
SCAN_LIMIT = 150  # per kind, before the per-record gate
COUNT_TTL = 60  # seconds the badge count is cached per person
SENT_BACK = PREFIX

# Thresholds the checks use (the prototype's; one place to change them).
# The rate tolerance and the scope-change share are BuildSuite Core Settings (review_threshold).
URGENT_DAYS = 2  # a material request needed within this many days is urgent
EXPENSE_LARGE = 25000  # an expense at or above this is flagged


def review_threshold(fieldname: str) -> float:
	"""A Review threshold from BuildSuite Core Settings as a fraction (5% -> 0.05); 5% if unset.

	fieldname: review_rate_tolerance (a material request line priced more than this over the
	Rate Master is flagged) or review_scope_change_share (a scope change adding more than this
	share to the approved estimate is flagged).
	"""
	pct = 0
	# Until the site migrates the field doesn't exist yet: keep the 5% the checks always used.
	if frappe.get_meta("BuildSuite Core Settings").has_field(fieldname):
		pct = flt(frappe.db.get_single_value("BuildSuite Core Settings", fieldname))
	return (pct or 5.0) / 100


SPEC = {
	"mr": {
		"doctype": "Material Request",
		"label": "Material requests",
		"one": "Material request",
		"workflow": True,  # waiting = a review state of the active workflow (utils.workflow_review)
		"waiting": {"docstatus": 0},
		"fields": [
			"name",
			"title",
			"project",
			"company",
			"schedule_date",
			"workflow_state",
			"owner",
			"modified",
		],
		"by": "owner",
		"route": "/procurement/material-requests/{name}",
	},
	"stage": {
		"doctype": "Stage Planning",
		"label": "Stage plans",
		"one": "Stage plan",
		"workflow": True,
		"waiting": {},
		"fields": [
			"name",
			"stage_name",
			"project",
			"company",
			"planned_start",
			"planned_end",
			"workflow_state",
			"owner",
			"modified",
		],
		"by": "owner",
		"route": "/stage-plannings/{name}",
	},
	"sco": {
		"doctype": "Scope Change Order",
		"label": "Scope changes",
		"one": "Scope change",
		"waiting": {"status": "Pending Approval"},
		"fields": [
			"name",
			"title",
			"project",
			"company",
			"type",
			"impact",
			"recoverable",
			"raised_by",
			"owner",
			"modified",
		],
		"by": "raised_by",
		"route": "/sco/{name}",
	},
	"boq": {
		"doctype": "BOQ",
		"label": "Estimates",
		"one": "Estimate",
		"waiting": {"status": "Submitted"},
		"fields": [
			"name",
			"title",
			"project",
			"company",
			"revision",
			"total",
			"prepared_by",
			"owner",
			"modified",
		],
		"by": "prepared_by",
		"route": "/boq/{name}",
	},
	"mb": {
		"doctype": "Measurement Book",
		"label": "Measurements",
		"one": "Measurement book",
		"waiting": {"status": "Draft"},
		"fields": ["name", "work_order", "project", "company", "date", "measured_by", "owner", "modified"],
		"by": "measured_by",
		"route": "/measurement-books/{name}",
	},
	"expense": {
		"doctype": "Expense Entry",
		"label": "Expenses",
		"one": "Expense",
		"waiting": {"docstatus": 0},
		"fields": [
			"name",
			"description",
			"project",
			"company",
			"date",
			"total_amount",
			"raised_by",
			"owner",
			"modified",
		],
		"by": "raised_by",
		"route": "/project-finance/expenses",
	},
	"petty": {
		"doctype": "Petty Cash Request",
		"label": "Petty cash",
		"one": "Petty cash request",
		"waiting": {"status": "Requested"},
		"fields": [
			"name",
			"purpose",
			"project",
			"company",
			"request_date",
			"amount",
			"requested_by",
			"owner",
			"modified",
		],
		"by": "requested_by",
		"route": "/project-finance/petty-cash",
	},
}

# What each kind's actions are called (Core's own words where it has them; workflow kinds use the
# workflow's own action names).
APPROVE_LABEL = {"sco": "Approve", "boq": "Approve", "mb": "Certify", "expense": "Verify"}
SEND_BACK_LABEL = {"sco": "Reject"}  # everything else: "Send back"


# --------------------------------------------------------------------------------------------- #
# kinds from installed apps (SDK 1.15)
# --------------------------------------------------------------------------------------------- #

APP_KINDS_HOOK = "buildsuite_review_kinds"


def _skip(source, key, why):
	"""A kind an app declared that Review cannot use: say why in the log, and leave it out."""
	frappe.logger("buildsuite_core").warning(
		f"Review: skipped the approval kind {key!r} from {source}: {why}"
	)


def _app_spec(kind, source, taken_keys, taken_doctypes):
	"""The SPEC entry for one kind an app declared, or None (logged) when it cannot be used."""
	key = kind.get("key") if isinstance(kind, dict) else None
	if not key or not isinstance(key, str) or ":" in key:
		return _skip(source, key, "a kind needs a key, without a colon")
	if key in SPEC or key in taken_keys:
		return _skip(source, key, "the key is already a Review kind")
	doctype = kind.get("doctype")
	if not doctype or not isinstance(doctype, str) or not frappe.db.exists("DocType", doctype):
		return _skip(source, key, f"there is no document type {doctype!r}")
	if doctype in taken_doctypes:
		return _skip(source, key, f"{doctype} is already a Review kind")
	if not get_workflow_name(doctype):
		return _skip(source, key, f"no active workflow governs {doctype}")
	meta = frappe.get_meta(doctype)
	if meta.istable or meta.issingle:
		return _skip(source, key, f"{doctype} is a child table or a single")
	field = state_field(doctype)

	by = kind.get("by") or "owner"
	if by != "owner" and not meta.has_field(by):
		_skip(source, key, f"{doctype} has no field {by!r}: the requester is the record's owner")
		by = "owner"
	title_field = kind.get("title_field") or meta.title_field
	if title_field and not meta.has_field(title_field):
		title_field = None

	fields = ["name", "owner", "modified", field, by, title_field]
	fields += [f for f in ("project", "company") if meta.has_field(f)]
	fields += [f for f in kind.get("fields") or [] if isinstance(f, str) and meta.has_field(f)]

	route = kind.get("route")
	try:
		ok = isinstance(route, str) and route.startswith("/") and route.format(name="x")
	except (KeyError, IndexError, ValueError):
		ok = False
	if not ok:
		if route:
			_skip(source, key, f"the route {route!r} is not a path with {{name}}: the generic record view")
		route = "/records/" + quote(doctype, safe="") + "/{name}"

	checks = kind.get("checks")
	return {
		"doctype": doctype,
		"label": kind.get("label") or doctype,
		"one": kind.get("one") or doctype,
		"workflow": True,
		"waiting": {},
		"fields": list(dict.fromkeys(f for f in fields if f)),
		"by": by,
		"route": route,
		"title_field": title_field,
		"state_field": field,
		"checks": checks if isinstance(checks, str) else None,
		"app": source,
	}


HOOK_ERROR_LOG_EVERY = 3600  # seconds


def _log_hook_error(path, title):
	"""Log a broken approval-kinds hook at most once an hour per hook: Review reads the hooks on
	every request, and one Error Log per request would bury the log."""
	key = f"bs_review_kinds_error:{path}"
	if frappe.cache.get_value(key):
		return
	frappe.cache.set_value(key, 1, expires_in_sec=HOOK_ERROR_LOG_EVERY)
	frappe.log_error(title)


@request_cache
def _app_specs():
	"""{key: spec} for the kinds installed apps declare (hook buildsuite_review_kinds), worked out
	once per request: hooks differ per site. A kind that cannot be used is left out and logged; a
	hook that fails costs only its own kinds."""
	specs = {}
	taken_doctypes = {s["doctype"] for s in SPEC.values()}
	for path in frappe.get_hooks(APP_KINDS_HOOK) or []:
		try:
			declared = frappe.get_attr(path)() or []
		except Exception:
			_log_hook_error(path, f"Review: the approval kinds hook {path} failed")
			continue
		for kind in declared:
			try:
				spec = _app_spec(kind, path, specs, taken_doctypes)
			except Exception:
				_log_hook_error(path, f"Review: an approval kind from {path} could not be read")
				continue
			if spec:
				specs[kind["key"]] = spec
				taken_doctypes.add(spec["doctype"])
	return specs


def review_kinds():
	"""Every Review kind on this site: Core's, then the installed apps'."""
	return KINDS + tuple(_app_specs())


def kind_spec(kind):
	"""The SPEC entry of a kind, Core's or an app's (KeyError for an unknown kind)."""
	return SPEC[kind] if kind in SPEC else _app_specs()[kind]


def _require_kind(kind):
	if kind not in review_kinds():
		frappe.throw(_("Unknown kind {0}").format(kind))


def _no_actions():
	return {
		"approve": None,
		"send_back": None,
		"approve_action": None,
		"send_back_action": None,
		"reason_required": True,
		"finish_in_core": False,
		"pay": None,
	}


# --------------------------------------------------------------------------------------------- #
# who may act
# --------------------------------------------------------------------------------------------- #


def _roles():
	"""The user's roles, once per request (keyed by user: tests switch users in one process)."""
	cache = getattr(frappe.local, "_bs_review_roles", None)
	if cache is None or cache[0] != frappe.session.user:
		cache = frappe.local._bs_review_roles = (frappe.session.user, set(frappe.get_roles()))
	return cache[1]


def _role_gate(kind):
	"""For role-gated kinds: may the user act at all? None for kinds gated per record."""
	if kind in ("sco", "boq"):
		return bool(_roles() & set(BOQ_APPROVE_ROLES))
	if kind in ("expense", "petty"):
		return bool(_roles() & set(PETTY_CASH_DISBURSE_ROLES))
	return None


def _actions(kind, doc):
	"""{approve, send_back, finish_in_core} for the user on this record (labels), plus the workflow
	action names behind them for the workflow kinds."""
	out = _no_actions()
	if kind_spec(kind).get("workflow"):
		approve, reject = decision_actions(doc)
		if approve:
			out["approve"], out["approve_action"] = _(approve), approve
		if reject:
			out["send_back"], out["send_back_action"] = _("Send back"), reject
	elif kind == "petty":
		# Paying needs an account and a date: the full app's Disburse form, or BuildSuite Field's
		# Pay sheet (both api.petty_cash.disburse). Whoever may pay gets both.
		may_pay = bool(_role_gate(kind))
		out["finish_in_core"] = may_pay
		out["pay"] = _("Pay") if may_pay else None
	elif kind == "mb":
		if frappe.has_permission("Measurement Book", "write", doc=doc):
			out["approve"] = _(APPROVE_LABEL[kind])
			out["send_back"] = _("Send back")
	elif _role_gate(kind):
		out["approve"] = _(APPROVE_LABEL[kind])
		out["send_back"] = _(SEND_BACK_LABEL.get(kind, "Send back"))
	return out


def _actionable(actions):
	return bool(actions["approve"] or actions["send_back"] or actions["finish_in_core"])


# --------------------------------------------------------------------------------------------- #
# rows
# --------------------------------------------------------------------------------------------- #


def _readable(kind):
	try:
		return frappe.has_permission(kind_spec(kind)["doctype"], "read")
	except Exception:
		return False


def _company_filter(filters, doctype=None):
	"""The working company's filter, on a document type that has a company (all of Core's kinds do;
	an app's kind may not)."""
	if doctype and not frappe.get_meta(doctype).has_field("company"):
		return filters
	try:
		from buildsuite_core.utils.project import company_scope

		company = company_scope()
	except Exception:
		company = None
	if company:
		filters = {**filters, "company": company}
	return filters


def _rows(kind, filters, limit=SCAN_LIMIT):
	spec = kind_spec(kind)
	if not _readable(kind):
		return []
	try:
		return frappe.get_list(
			spec["doctype"],
			filters=_company_filter(filters, spec["doctype"]),
			fields=spec["fields"],
			order_by="modified desc",
			limit=limit,
		)
	except Exception:
		frappe.log_error(f"Review: could not list {spec['doctype']}")
		return []


def _sent_back_held(kind, rows):
	"""Measurement books and expenses have no submitted state: one sent back stays out of Review
	until it is edited again."""
	if kind not in ("mb", "expense"):
		return set()
	return held_since_send_back(kind_spec(kind)["doctype"], rows)


def _waiting(kind, states=None):
	"""The filters for "waiting for a decision"; None when nothing of this kind can be waiting.
	Workflow kinds: in one of `states` (default: every review state of the active workflow)."""
	spec = kind_spec(kind)
	if not spec.get("workflow"):
		return dict(spec["waiting"])
	if states is None:
		states = list(review_states(spec["doctype"]))
	field = state_field(spec["doctype"])
	if not states or not field:
		return None
	return {**spec["waiting"], field: ["in", states]}


def _is_waiting(kind, doc):
	filters = _waiting(kind)
	if filters is None:
		return False
	for field, value in filters.items():
		have = doc.get(field)
		if isinstance(value, list) and value[0] == "in":
			if have not in value[1]:
				return False
		elif have != value:
			return False
	return True


def _mine(kind):
	"""(row, doc-or-None, actions) for every record of this kind waiting on the user."""
	gate = _role_gate(kind)
	if gate is False:
		return []
	spec = kind_spec(kind)
	filters = _waiting(kind, my_review_states(spec["doctype"], _roles()) if spec.get("workflow") else None)
	if filters is None:
		return []
	rows = _rows(kind, filters)
	held = _sent_back_held(kind, rows)
	out = []
	for row in rows:
		if row.name in held:
			continue
		doc = None
		if spec.get("workflow") or kind == "mb":
			try:
				doc = frappe.get_doc(kind_spec(kind)["doctype"], row.name)
			except Exception:
				continue
		actions = _actions(kind, doc or row)
		if _actionable(actions):
			out.append((row, doc, actions))
	return out


def _others(kind):
	"""What the user raised that is waiting on someone else."""
	filters = _waiting(kind)
	if filters is None:
		return []
	filters[kind_spec(kind)["by"]] = frappe.session.user
	return [(row, None, _no_actions()) for row in _rows(kind, filters)]


def _done_today():
	"""(kind, name, what) the user decided today."""
	today = nowdate()
	user = frappe.session.user
	start = f"{today} 00:00:00"
	done = []
	seen = set()

	def add(kind, name, what):
		if (kind, name) not in seen:
			seen.add((kind, name))
			done.append((kind, name, what))

	kind_of = {kind_spec(k)["doctype"]: k for k in review_kinds()}
	for c in frappe.get_all(
		"Comment",
		filters={
			"owner": user,
			"creation": [">=", start],
			"comment_type": ["in", ["Workflow", "Comment"]],
			"reference_doctype": ["in", list(kind_of)],
		},
		fields=["reference_doctype", "reference_name", "comment_type", "content"],
		order_by="creation desc",
	):
		content = frappe.utils.strip_html(c.content or "").strip()
		if c.comment_type == "Comment" and not content.startswith(SENT_BACK):
			continue
		what = _("Sent back") if content.startswith(SENT_BACK) else content
		add(kind_of[c.reference_doctype], c.reference_name, what)
	for row in _rows("boq", {"approved_by": user, "approved_date": today}):
		add("boq", row.name, _("Approved"))
	for row in _rows("mb", {"certified_by": user, "status": "Certified", "modified": [">=", start]}):
		add("mb", row.name, _("Certified"))
	for row in _rows("expense", {"docstatus": 1, "modified_by": user, "modified": [">=", start]}):
		add("expense", row.name, _("Verified"))
	return done


# --------------------------------------------------------------------------------------------- #
# items and checks
# --------------------------------------------------------------------------------------------- #


def _money(value, company=None):
	currency = frappe.get_cached_value("Company", company, "default_currency") if company else None
	return fmt_money(flt(value), currency=currency)


def _date(value):
	return formatdate(value, "d MMM yyyy") if value else ""


def _plural(n, one, many=None):
	return f"{n} {one if n == 1 else (many or one + 's')}"


def _project_names(rows):
	names = {r.project for r in rows if r.get("project")}
	if not names:
		return {}
	return dict(
		frappe.get_all(
			"Project", filters={"name": ["in", list(names)]}, fields=["name", "project_name"], as_list=True
		)
	)


def _check(ok, text):
	return {"ok": bool(ok), "text": text}


def _mr_lines(doc):
	stock = {}
	if doc.project:
		try:
			from buildsuite_core.api.material_consumption import get_site_stock

			for r in get_site_stock(doc.project).get("rows") or []:
				stock[r.item_code] = flt(r.available)
		except Exception:
			stock = {}
	return [
		{
			"item_code": i.item_code,
			"item_name": i.item_name or i.item_code,
			"uom": i.uom or i.stock_uom,
			"qty": flt(i.qty),
			"rate": flt(i.rate),
			"amount": flt(i.amount) or flt(i.qty) * flt(i.rate),
			"amount_text": _money(flt(i.amount) or flt(i.qty) * flt(i.rate), doc.company),
			"at_site": stock.get(i.item_code, 0),
			"cost_code": i.get("custom_cost_code_item") or i.get("custom_cost_code_group"),
		}
		for i in doc.items
	]


def _mr_checks(doc, lines):
	checks = []
	at_site = [l for l in lines if l["at_site"] > 0]
	for l in at_site:
		checks.append(
			_check(
				False,
				_("{0} {1} of {2} is already at site").format(
					flt(l["at_site"], 3), l["uom"] or "", l["item_name"]
				),
			)
		)
	if not at_site:
		checks.append(_check(True, _("None of these items is already in stock at site")))

	# The same items on another open request of the project.
	dupes = []
	if doc.project and lines:
		others = frappe.get_all(
			"Material Request Item",
			filters={
				"parent": ["!=", doc.name],
				"item_code": ["in", [l["item_code"] for l in lines]],
			},
			fields=["parent", "item_code", "item_name"],
		)
		if others:
			open_mrs = {
				m.name: m.workflow_state or m.status
				for m in frappe.get_all(
					"Material Request",
					filters={
						"name": ["in", list({o.parent for o in others})],
						"project": doc.project,
						"docstatus": ["<", 2],
						"workflow_state": ["in", ["Pending Approval", "Approved"]],
						"per_ordered": ["<", 100],
					},
					fields=["name", "workflow_state", "status"],
				)
			}
			for o in others:
				if o.parent in open_mrs and (o.item_code, o.parent) not in {(d[0], d[1]) for d in dupes}:
					dupes.append((o.item_code, o.parent, o.item_name or o.item_code, open_mrs[o.parent]))
	for _code, mr, name, state in dupes[:5]:
		checks.append(_check(False, _("{0} is also on {1} ({2})").format(name, mr, state)))
	if not dupes:
		checks.append(_check(True, _("No other open request for the same items on this project")))

	# Lines priced over the Rate Master.
	item_masters = {}
	codes = [l["item_code"] for l in lines if l["rate"]]
	if codes and frappe.get_meta("Item").has_field("custom_rate_master"):
		item_masters = dict(
			frappe.get_all(
				"Item", filters={"name": ["in", codes]}, fields=["name", "custom_rate_master"], as_list=True
			)
		)
	masters = {m for m in item_masters.values() if m}
	rates = (
		dict(
			frappe.get_all(
				"Construction Rate Master",
				filters={"name": ["in", list(masters)]},
				fields=["name", "current_rate"],
				as_list=True,
			)
		)
		if masters
		else {}
	)
	tolerance = review_threshold("review_rate_tolerance")
	for l in lines:
		ref = flt(rates.get(item_masters.get(l["item_code"])))
		if ref and l["rate"] > ref * (1 + tolerance):
			checks.append(
				_check(
					False,
					_("{0} is estimated at {1}, {2}% over the Rate Master's {3}").format(
						l["item_name"],
						_money(l["rate"], doc.company),
						round((l["rate"] / ref - 1) * 100),
						_money(ref, doc.company),
					),
				)
			)

	no_code = sum(1 for l in lines if not l["cost_code"])
	if no_code:
		checks.append(
			_check(
				False,
				_("{0} has no cost code, so the cost will not reach the BOQ").format(
					_plural(no_code, _("line"))
				),
			)
		)
	else:
		checks.append(_check(True, _("Every line carries a cost code")))

	if doc.schedule_date:
		days = date_diff(doc.schedule_date, nowdate())
		if days < 0:
			checks.append(
				_check(False, _("Needed by {0}, which has passed").format(_date(doc.schedule_date)))
			)
		else:
			when = _("today") if days == 0 else _("in {0}").format(_plural(days, _("day")))
			checks.append(_check(True, _("Needed by {0} ({1})").format(_date(doc.schedule_date), when)))
	return checks


def _stage_checks(doc):
	checks = []
	n = len(doc.get("stage_planning_tasks") or [])
	checks.append(
		_check(
			n > 0,
			_("{0} planned in this stage").format(_plural(n, _("task")))
			if n
			else _("No tasks are planned in this stage yet"),
		)
	)
	if doc.planned_start and doc.planned_end:
		if getdate(doc.planned_end) < getdate(doc.planned_start):
			checks.append(_check(False, _("Planned end is before the planned start")))
		else:
			checks.append(
				_check(True, _("Runs {0} to {1}").format(_date(doc.planned_start), _date(doc.planned_end)))
			)
	else:
		checks.append(_check(False, _("Planned dates are missing")))
	deps = [d.stage for d in doc.get("dependencies") or [] if d.stage]
	if deps:
		states = dict(
			frappe.get_all(
				"Stage Planning",
				filters={"name": ["in", deps]},
				fields=["name", "workflow_state"],
				as_list=True,
			)
		)
		waiting = [d for d in deps if states.get(d) != "Approved"]
		if waiting:
			names = dict(
				frappe.get_all(
					"Stage Planning",
					filters={"name": ["in", waiting]},
					fields=["name", "stage_name"],
					as_list=True,
				)
			)
			checks.append(
				_check(
					False,
					_("Depends on {0}, not approved yet").format(
						", ".join(names.get(w) or w for w in waiting)
					),
				)
			)
	return checks


def _approved_boq_amount(project):
	from buildsuite_core.utils.boq_lookup import approved_boq_amount

	return approved_boq_amount(project)


def _sco_checks(row):
	checks = [
		_check(
			row.recoverable,
			_("Recoverable from the client")
			if row.recoverable
			else _("Not recoverable: the cost stays with us"),
		)
	]
	planned = _approved_boq_amount(row.project)
	if planned:
		share = flt(row.impact) / flt(planned)
		pct = round(share * 100, 1)
		limit = review_threshold("review_scope_change_share")
		checks.append(
			_check(
				share <= limit,
				_("Adds {0}% to the approved estimate ({1})").format(pct, _money(planned, row.company))
				if share > limit
				else _("Adds {0}% to the approved estimate").format(pct),
			)
		)
	else:
		checks.append(_check(False, _("The project has no approved estimate to measure this against")))
	return checks


def _boq_checks(row):
	n = frappe.db.count("BOQ Item", {"boq": row.name})
	no_rate = frappe.db.count("BOQ Item", {"boq": row.name, "rate": ["in", [0, None]]}) if n else 0
	checks = [
		_check(
			n > 0,
			_("{0}, {1} in total").format(_plural(n, _("line")), _money(row.total, row.company))
			if n
			else _("The estimate has no lines"),
		)
	]
	if no_rate:
		checks.append(_check(False, _("{0} has no rate").format(_plural(no_rate, _("line")))))
	return checks


def _mb_checks(doc):
	n = len(doc.get("entries") or [])
	return [
		_check(
			n > 0,
			_("{0} recorded").format(_plural(n, _("measurement"))) if n else _("No measurements recorded"),
		)
	]


def _expense_checks(row):
	lines = frappe.get_all(
		"Expense Entry Table",
		filters={"parent": row.name, "parenttype": "Expense Entry"},
		fields=["cost_code_item", "cost_code_group", "project"],
	)
	has_code = bool(lines) and all(l.cost_code_item or l.cost_code_group for l in lines)
	project = row.project or next((l.project for l in lines if l.project), None)
	checks = [
		_check(
			has_code,
			_("Carries a cost code") if has_code else _("No cost code, so it will not reach the BOQ Actual"),
		),
		_check(bool(project), _("Booked to {0}").format(project) if project else _("No project on it")),
	]
	if flt(row.total_amount) >= EXPENSE_LARGE:
		checks.append(
			_check(
				False,
				_("{0} is above the {1} a site spend usually runs to").format(
					_money(row.total_amount, row.company), _money(EXPENSE_LARGE, row.company)
				),
			)
		)
	return checks


def _app_checks(kind, doc):
	"""An app kind's checks: its own function, fn(doc) -> [{"ok": bool, "text": str}]."""
	path = kind_spec(kind).get("checks")
	if not path or doc is None:
		return []
	return [
		_check(c.get("ok"), str(c.get("text") or ""))
		for c in frappe.get_attr(path)(doc) or []
		if isinstance(c, dict) and c.get("text")
	]


def _checks(kind, row, doc, lines=None):
	try:
		if kind not in SPEC:
			return _app_checks(kind, doc)
		if kind == "mr":
			return _mr_checks(doc, lines if lines is not None else _mr_lines(doc))
		if kind == "stage":
			return _stage_checks(doc)
		if kind == "sco":
			return _sco_checks(row)
		if kind == "boq":
			return _boq_checks(row)
		if kind == "mb":
			return _mb_checks(doc)
		if kind == "expense":
			return _expense_checks(row)
		if kind == "petty":
			return [_check(False, _("Pick the account to pay it from"))]
	except Exception:
		frappe.log_error(f"Review: checks failed for {kind} {row.name}")
	return []


def _mr_title(doc):
	names = [(i.item_name or i.item_code or "").split(" - ")[0].split(" — ")[0] for i in doc.items]
	if not names:
		return doc.title or doc.name
	title = " and ".join(names[:2]) if len(names) <= 2 else ", ".join(names[:2])
	if len(names) > 2:
		title += " " + _("and {0} more").format(_plural(len(names) - 2, _("item")))
	return title


def _item(kind, row, doc, actions, project_names, with_checks=True, sub=None):
	spec = kind_spec(kind)
	by = row.get(spec["by"]) or row.get("owner")
	urgent = False
	title, line = row.name, ""
	if kind == "mr":
		doc = doc or frappe.get_doc("Material Request", row.name)
		lines = _mr_lines(doc) if with_checks else None
		value = sum(flt(i.amount) or flt(i.qty) * flt(i.rate) for i in doc.items)
		title = _mr_title(doc)
		line = f"{_money(value, row.company)} · {_plural(len(doc.items), _('line'))}"
		if row.get("workflow_state"):
			line += f" · {_(row.workflow_state)}"
		urgent = bool(row.schedule_date) and date_diff(row.schedule_date, nowdate()) <= URGENT_DAYS
	elif kind == "stage":
		title = _("{0} stage plan").format(row.stage_name or row.name)
		line = _(row.workflow_state) if row.get("workflow_state") else ""
	elif kind == "sco":
		title = row.title or row.name
		line = f"{row.type or _('Scope change')} · {_money(row.impact, row.company)}"
	elif kind == "boq":
		title = row.title or row.name
		line = _("Revision {0} · {1}").format(cint(row.revision) or 1, _money(row.total, row.company))
	elif kind == "mb":
		title = _("Measurement book {0}").format(row.name)
		line = _("Against {0}").format(row.work_order) if row.work_order else ""
	elif kind == "expense":
		title = row.description or row.name
		line = _money(row.total_amount, row.company)
	elif kind == "petty":
		title = row.purpose or row.name
		line = _money(row.amount, row.company)
	elif kind not in SPEC:
		# An app's kind: its title field and the workflow state, like a stage plan.
		title = (row.get(spec["title_field"]) if spec["title_field"] else None) or row.name
		state = row.get(spec["state_field"])
		line = _(state) if state else ""
	checks = _checks(kind, row, doc, lines if kind == "mr" else None) if with_checks else []
	to_decide = [c for c in checks if not c["ok"]]
	item = {
		"key": f"{kind}:{row.name}",
		"kind": kind,
		"kind_label": _(spec["one"]),
		"doctype": spec["doctype"],
		"name": row.name,
		"title": title,
		"sub": sub or line,
		"project": row.get("project"),
		"project_name": project_names.get(row.get("project")) or row.get("project"),
		"from_user": by,
		"from_name": get_fullname(by) if by else "",
		"at": str(row.modified),
		"urgent": urgent,
		"checks": checks,
		"to_decide": len(to_decide),
		"clean": with_checks and not to_decide,
		"state": row.get(spec.get("state_field") or "workflow_state") or row.get("status"),
		"actions": actions,
		"route": spec["route"].format(name=quote(row.name, safe="") if kind not in SPEC else row.name),
	}
	if kind == "mr" and with_checks and lines is not None:
		item["lines"] = lines
	return item


# --------------------------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------------------------- #


def _count_key():
	return f"bs_review_count:{frappe.local.site}:{frappe.session.user}"


@frappe.whitelist()
def get_review_count() -> int:
	"""How many decisions wait on the user (the nav badge): no checks, cached for a minute."""
	cached = frappe.cache.get_value(_count_key())
	if cached is not None:
		return cint(cached)
	n = sum(len(_mine(kind)) for kind in review_kinds())
	frappe.cache.set_value(_count_key(), n, expires_in_sec=COUNT_TTL)
	return n


def _clear_count():
	frappe.cache.delete_value(_count_key())


@frappe.whitelist()
def get_review_queue(
	scope: str = "mine",
	kind: str | None = None,
	search: str | None = None,
	start: int = 0,
	page_length: int | None = None,
	order: str | None = None,
) -> dict:
	"""The inbox: items of one scope ("mine" waiting on me, "others" I raised, "done" decided by me
	today), with checks for "mine", counts per scope and per kind.

	The kind filter, the search and the order apply to the whole scope; only then is the list cut to
	PAGE_LIMIT. `total` is how many match, so the page can say when it shows fewer.

	With page_length (the Field app's Load more), the page is that slice of the same ordered scope
	from `start` instead, and `has_more` says whether another page follows.

	`order`: "urgent" (the default: urgent first, then newest) or "oldest" (oldest first: what has
	waited longest, the prototype's order). Either applies to the whole scope before the cut, so
	appended pages read on from each other."""
	scope = scope if scope in ("mine", "others", "done") else "mine"
	if kind:
		_require_kind(kind)

	collected = []  # (kind, row, doc, actions, sub)
	if scope == "mine":
		for k in review_kinds():
			collected += [(k, r, d, a, None) for r, d, a in _mine(k)]
	elif scope == "others":
		for k in review_kinds():
			collected += [(k, r, d, a, _("Waiting on the approver")) for r, d, a in _others(k)]
	else:
		by_kind = {}
		for k, name, what in _done_today():
			by_kind.setdefault(k, {})[name] = what
		none = _no_actions()
		for k, names in by_kind.items():
			for r in _rows(k, {"name": ["in", list(names)]}):
				collected.append((k, r, None, none, names.get(r.name)))

	kinds = {}
	for k, *_rest in collected:
		kinds[k] = kinds.get(k, 0) + 1
	if scope == "mine":
		# The full "mine" queue was just worked out: it is the badge count too.
		frappe.cache.set_value(_count_key(), len(collected), expires_in_sec=COUNT_TTL)
	if kind:
		collected = [c for c in collected if c[0] == kind]

	# Search and order the whole scope on the cheap fields (no checks), then cut.
	project_names = _project_names([c[1] for c in collected])
	entries = [
		(_item(k, r, d, a, project_names, with_checks=False, sub=sub), (k, r, d, a, sub))
		for k, r, d, a, sub in collected
	]
	q = (search or "").strip().lower()
	if q:
		entries = [
			(i, c)
			for i, c in entries
			if q in (i["title"] or "").lower()
			or q in i["name"].lower()
			or q in (i["project_name"] or "").lower()
		]
	if order == "oldest":
		# What has waited longest first (name breaks ties, so pages never shuffle).
		entries.sort(key=lambda e: (e[0]["at"] or "", e[0]["name"]))
	else:
		# Urgent first (for "mine"), newest first within that.
		entries.sort(key=lambda e: e[0]["at"], reverse=True)
		if scope == "mine":
			entries.sort(key=lambda e: not e[0]["urgent"])
	if page_length:
		from buildsuite_core.utils.field_paging import page_args

		start, page_length = page_args(start, page_length)
		page = entries[start : start + page_length]
	else:
		start, page = 0, entries[:PAGE_LIMIT]

	if scope == "mine":
		# Checks only for the rows on the page; on the page, those with something to decide first.
		# A paged list keeps the scope's order, so the pages it appends read on from each other.
		items = [_item(k, r, d, a, project_names, sub=sub) for _i, (k, r, d, a, sub) in page]
		if not page_length:
			items.sort(key=lambda i: (not i["urgent"], i["to_decide"] == 0))
	else:
		items = [i for i, _c in page]
	return {
		"scope": scope,
		"items": items,
		"total": len(entries),
		"has_more": len(entries) > start + len(page),
		"kinds": [
			{"kind": k, "label": _(kind_spec(k)["label"]), "count": kinds[k]}
			for k in review_kinds()
			if kinds.get(k)
		],
		"counts": {"mine": get_review_count()},
	}


@frappe.whitelist()
def get_review_item(kind: str, name: str) -> dict:
	"""One item with its checks (and, for a material request, its lines with what is at site)."""
	_require_kind(kind)
	spec = kind_spec(kind)
	doc = frappe.get_doc(spec["doctype"], name)
	doc.check_permission("read")
	row = frappe._dict({f: doc.get(f) for f in spec["fields"]})
	actions = _actions(kind, doc)
	waiting = _is_waiting(kind, doc)
	if not waiting:
		actions = _no_actions()
	item = _item(kind, row, doc, actions, _project_names([row]))
	item["waiting"] = waiting
	return item


@frappe.whitelist(methods=["POST"])
def decide(kind: str, name: str, decision: str, reason: str | None = None) -> dict:
	"""Approve (certify, verify) or send back one item, through the kind's own Core endpoint;
	those enforce who may, this only refuses early what the item's actions already rule out."""
	_require_kind(kind)
	spec = kind_spec(kind)
	doc = frappe.get_doc(spec["doctype"], name)
	doc.check_permission("read")
	actions = _actions(kind, doc)
	what = _(spec["one"])

	if decision == "approve":
		if not actions["approve"]:
			frappe.throw(_("You cannot approve this {0}.").format(what.lower()), frappe.PermissionError)
		if spec.get("workflow"):
			from buildsuite_core.api.workflow import apply_action

			apply_action(spec["doctype"], name, actions["approve_action"])
		elif kind == "sco":
			from buildsuite_core.api.sco import approve_sco

			approve_sco(name)
		elif kind == "boq":
			from buildsuite_core.api.boq import approve_boq

			approve_boq(name)
		elif kind == "mb":
			from buildsuite_core.api.subcontract import certify_measurement_book

			certify_measurement_book(name)
		elif kind == "expense":
			from buildsuite_core.api.expense_entry import submit_expense

			submit_expense(name)
		done = {"mb": _("Certified {0}."), "expense": _("Verified {0}.")}.get(kind, _("Approved {0}."))
		message = done.format(name)

	elif decision == "send_back":
		if not actions["send_back"]:
			frappe.throw(_("You cannot send this {0} back.").format(what.lower()), frappe.PermissionError)
		reason = require_reason(reason)
		if kind not in SPEC:
			# An app's kind: the workflow's send-back action, the reason as a comment and a to-do.
			from buildsuite_core.api.workflow import apply_action

			apply_action(spec["doctype"], name, actions["send_back_action"])
			record_send_back(doc, reason, doc.get(spec["by"]) or doc.owner, what)
		elif kind == "mr":
			from buildsuite_core.api.material_request import send_back_material_request

			send_back_material_request(name, reason)
		elif kind == "boq":
			from buildsuite_core.api.boq import send_back_boq

			send_back_boq(name, reason)
		elif kind == "mb":
			from buildsuite_core.api.subcontract import send_back_measurement_book

			send_back_measurement_book(name, reason)
		elif kind == "expense":
			from buildsuite_core.api.expense_entry import send_back_expense

			send_back_expense(name, reason)
		else:
			by = doc.get(spec["by"]) or doc.owner
			if kind == "stage" and actions["send_back_action"] != "Reject":
				# A configured workflow whose send-back action is not "Reject": Core's
				# reject_stage_planning applies "Reject" only, so keep the reason as a comment.
				from buildsuite_core.api.workflow import apply_action

				apply_action(spec["doctype"], name, actions["send_back_action"])
				record_send_back(doc, reason, by, what)
			else:
				# Stage plans and scope changes keep the reason themselves; add the requester's to-do.
				if kind == "stage":
					from buildsuite_core.buildsuite_core.doctype.stage_planning.stage_planning import (
						reject_stage_planning,
					)

					reject_stage_planning(name, reason)
				else:
					from buildsuite_core.api.sco import reject_sco

					reject_sco(name, reason)
				record_send_back(doc, reason, by, what, comment=False)
		message = _("Sent {0} back with your note.").format(name)
	else:
		frappe.throw(_("Unknown decision {0}").format(decision))

	_clear_count()
	return {"ok": True, "message": message}


@frappe.whitelist(methods=["POST"])
def ask_requester(kind: str, name: str, note: str | None = None) -> dict:
	"""Put a question on the requester's to-do list; the item stays in Review."""
	_require_kind(kind)
	spec = kind_spec(kind)
	doc = frappe.get_doc(spec["doctype"], name)
	doc.check_permission("read")
	by = doc.get(spec["by"]) or doc.owner
	text = _("About {0}: {1}").format(
		name, (note or "").strip() or _("please check the points raised in Review before I decide.")
	)
	if not todo_for(by, doc, text):
		frappe.throw(_("There is nobody else to ask about this one."))
	return {
		"ok": True,
		"message": _("Asked {0}: it is on their to-do list. {1} stays here until you decide.").format(
			get_fullname(by), name
		),
	}


@frappe.whitelist(methods=["POST"])
def approve_clean(items: str | list) -> dict:
	"""Approve the picked items whose checks are all clean (re-checked here, not trusted)."""
	picked = json.loads(items) if isinstance(items, str) else items or []
	done, refused = [], []
	for it in picked[:PAGE_LIMIT]:
		kind, name = it.get("kind"), it.get("name")
		# One savepoint per item: a refusal undoes that item only, not the ones approved before it.
		frappe.db.savepoint("review_approve_clean")
		try:
			item = get_review_item(kind, name)
			if not item["clean"] or not item["actions"]["approve"]:
				refused.append(
					{"key": f"{kind}:{name}", "message": _("Not clean any more, or not yours to approve")}
				)
				continue
			decide(kind, name, "approve")
			done.append(f"{kind}:{name}")
		except Exception as e:
			frappe.db.rollback(save_point="review_approve_clean")
			frappe.clear_messages()
			refused.append({"key": f"{kind}:{name}", "message": str(e)[:200]})
	_clear_count()
	return {"done": done, "refused": refused}

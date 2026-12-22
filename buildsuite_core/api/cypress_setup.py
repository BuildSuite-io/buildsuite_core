"""Provision deterministic persona test users for the Cypress e2e suite.

Dev/test only. Each user is enabled with a known password and its `persona`
Select set; the `sync_persona_roles` User validate hook then assigns the matching
BuildSuite role automatically. The emails + persona ids mirror PERSONA_USERS in
frontend/cypress/support/commands.js.

Run once before the suite:
    bench --site <site> execute buildsuite_core.api.cypress_setup.ensure_cypress_users
or with a custom password (matching Cypress `adminPassword` / CYPRESS_ADMIN_PWD):
    bench --site <site> execute buildsuite_core.api.cypress_setup.ensure_cypress_users --kwargs "{'password': 'secret'}"
"""

import frappe

# persona id (Cypress `loginAs`) -> (email, full_name, User.persona value).
# The persona id matches PERSONA_CAPS / the role slug in frontend/src/data/roles.js and
# PERSONA_USERS in frontend/cypress/support/commands.js (keep the three in sync). The
# persona value must match a Persona record name (see the Persona master / seed_personas).
CYPRESS_USERS = {
	"director": ("cypress-director@buildsuite.test", "Cypress Director", "Director / Owner"),
	"pm": ("cypress-pm@buildsuite.test", "Cypress PM", "Project Manager"),
	"estimator": ("cypress-estimator@buildsuite.test", "Cypress Estimator", "Estimator"),
	"qs": ("cypress-qs@buildsuite.test", "Cypress QS", "Quantity Surveyor"),
	"site-engineer": ("cypress-site-engineer@buildsuite.test", "Cypress Site Engineer", "Site Engineer"),
	"foreman": ("cypress-foreman@buildsuite.test", "Cypress Foreman", "Foreman / Supervisor"),
	"procurement": ("cypress-procurement@buildsuite.test", "Cypress Procurement", "Procurement Officer"),
	"store-keeper": ("cypress-store-keeper@buildsuite.test", "Cypress Store Keeper", "Store Keeper"),
	"accountant": ("cypress-accountant@buildsuite.test", "Cypress Accountant", "Accountant"),
	"hr-manager": ("cypress-hr-manager@buildsuite.test", "Cypress HR Manager", "HR Manager"),
	"admin": ("cypress-admin@buildsuite.test", "Cypress Admin", "System Manager (Admin)"),
	"bsa": ("cypress-bsa@buildsuite.test", "Cypress BSA", "BuildSuite Administrator"),
}


# dev/test-only fixture password; the function throws unless developer_mode / in_test.
@frappe.whitelist()  # nosemgrep
def ensure_cypress_users(password: str = "Cypress-Suite-2026!"):
	"""Idempotently create/refresh the Cypress persona test users. Returns a summary list.

	Password policy is bypassed for these throwaway test accounts so a simple,
	config-shared password works.
	"""
	if not (frappe.conf.developer_mode or frappe.flags.in_test):
		frappe.throw(frappe._("ensure_cypress_users is only available in developer / test mode"))

	summary = []
	for persona_id, (email, full_name, persona) in CYPRESS_USERS.items():
		first, _, last = full_name.partition(" ")
		if frappe.db.exists("User", email):
			doc = frappe.get_doc("User", email)
			doc.enabled = 1
			doc.persona = persona
			doc.new_password = password
			action = "updated"
		else:
			doc = frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": first or full_name,
					"last_name": last,
					"enabled": 1,
					"send_welcome_email": 0,
					"persona": persona,
					"new_password": password,
				}
			)
			action = "created"
		doc.flags.ignore_password_policy = True
		doc.save(ignore_permissions=True) if action == "updated" else doc.insert(ignore_permissions=True)
		summary.append(f"{action} {persona_id}: {email} (persona={persona})")

	# Dev-only helper run via `bench execute`, which does not auto-commit; the
	# explicit commit persists the provisioned users.
	frappe.db.commit()  # nosemgrep
	return summary


@frappe.whitelist()
def ensure_cypress_work_order():
	"""Return the name of a SUBMITTED Subcontractor Work Order, for detail-page e2e tests that
	need a real record (e.g. the cross-entity create-button gating spec). Reuses any existing
	submitted WO; otherwise provisions one (demo project + subcontractor + a line, then submit).
	Idempotent. Returns the WO name, or None if it couldn't provision one (spec skips)."""
	if not (frappe.conf.developer_mode or frappe.flags.in_test):
		frappe.throw(frappe._("ensure_cypress_work_order is only available in developer / test mode"))

	existing = frappe.db.get_value("Subcontractor Work Order", {"docstatus": 1}, "name")
	if existing:
		return existing

	try:
		from buildsuite_core.api import subcontract as sc

		company = frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value(
			"Company", {}, "name"
		)
		project = frappe.db.get_value("Project", {"company": company}, "name")
		if not project:
			project = (
				frappe.get_doc(
					{"doctype": "Project", "project_name": "Cypress WO Project", "company": company}
				)
				.insert(ignore_permissions=True)
				.name
			)
		sub = frappe.db.get_value("Supplier", {"supplier_group": "Subcontractor"}, "name")
		if not sub:
			grp = frappe.db.get_value("Supplier Group", {"supplier_group_name": "Subcontractor"}, "name")
			sub = (
				frappe.get_doc(
					{
						"doctype": "Supplier",
						"supplier_name": "Cypress Subcontractor",
						"supplier_group": grp or "Subcontractor",
					}
				)
				.insert(ignore_permissions=True)
				.name
			)

		out = sc.save_work_order(
			subcontractor=sub,
			project=project,
			lines=frappe.as_json([{"scope": "Tiling", "uom": "Nos", "qty": 10, "rate": 100}]),
		)
		doc = frappe.get_doc("Subcontractor Work Order", out["name"])
		doc.submit()
		frappe.db.commit()  # nosemgrep
		return doc.name
	except Exception:
		frappe.db.rollback()
		return None


@frappe.whitelist()
def ensure_cypress_bills():
	"""Return one draft + one submitted Subcontractor Bill name, for the detail-page action-gating
	e2e (Edit/Submit/Delete on a draft, Cancel on a submitted one). Reuses existing bills — the demo
	carries many — and returns None for a slot that has no record so the spec skips that half rather
	than fail. Read-only; dev/test only."""
	if not (frappe.conf.developer_mode or frappe.flags.in_test):
		frappe.throw(frappe._("ensure_cypress_bills is only available in developer / test mode"))

	return {
		"draft": frappe.db.get_value("Subcontractor Bill", {"docstatus": 0}, "name"),
		"submitted": frappe.db.get_value("Subcontractor Bill", {"docstatus": 1}, "name"),
	}


@frappe.whitelist()
def ensure_cypress_site_engineer_bill():
	"""A bill raised against a work order, with the Cypress Site Engineer on the work order's project
	team so they read both (subcontractor_bill_money.cy.js: the bill page, list and work order page
	show them no money). Reuses an existing bill. Returns {bill, work_order}, None each when the site
	has no such bill (the spec skips). Dev/test only."""
	_dev_only("ensure_cypress_site_engineer_bill")
	bill = frappe.db.get_value(
		"Subcontractor Bill",
		{"work_order": ["is", "set"], "docstatus": ["<", 2]},
		["name", "work_order"],
		as_dict=True,
	)
	if not bill:
		return {"bill": None, "work_order": None}
	from buildsuite_core.utils.project import _ensure_team_member

	project = frappe.db.get_value("Subcontractor Work Order", bill.work_order, "project")
	if project:
		_ensure_team_member(project, CYPRESS_USERS["site-engineer"][0])
		frappe.db.commit()  # nosemgrep
	return {"bill": bill.name, "work_order": bill.work_order}


@frappe.whitelist()
def ensure_cypress_material_request():
	"""Return a DRAFT Material Request name for the MR workflow e2e. With the seeded
	"Material Request Approval" workflow active, its detail should show the workflow's
	"Submit for Approval" transition instead of the plain docstatus Submit. Reuses an existing
	draft; otherwise provisions one with an HSN-coded item so india_compliance doesn't block the
	insert. Returns None if it can't provision (spec skips). Dev/test only."""
	if not (frappe.conf.developer_mode or frappe.flags.in_test):
		frappe.throw(frappe._("ensure_cypress_material_request is only available in developer / test mode"))

	existing = frappe.db.get_value("Material Request", {"docstatus": 0}, "name")
	if existing:
		return existing

	try:
		company = frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value(
			"Company", {}, "name"
		)
		project = frappe.db.get_value("Project", {"company": company}, "name")
		if not project:
			project = (
				frappe.get_doc(
					{"doctype": "Project", "project_name": "Cypress MR Project", "company": company}
				)
				.insert(ignore_permissions=True)
				.name
			)
		# An HSN-coded item keeps india_compliance from blocking the insert on this GST site.
		item = frappe.db.get_value("Item", {"gst_hsn_code": ["is", "set"]}, "name") or frappe.db.get_value(
			"Item", {}, "name"
		)
		wh = frappe.db.get_value(
			"Warehouse", {"is_group": 0, "company": company}, "name"
		) or frappe.db.get_value("Warehouse", {"is_group": 0}, "name")
		doc = frappe.get_doc(
			{
				"doctype": "Material Request",
				"material_request_type": "Purchase",
				"company": company,
				"project": project,
				"schedule_date": frappe.utils.today(),
				"items": [
					{"item_code": item, "qty": 1, "schedule_date": frappe.utils.today(), "warehouse": wh}
				],
			}
		).insert(ignore_permissions=True)
		frappe.db.commit()  # nosemgrep
		return doc.name
	except Exception:
		frappe.db.rollback()
		return None


@frappe.whitelist()
def ensure_cypress_records():
	"""Return existing record names (reusing demo data) for the comprehensive detail-page
	action-gating e2e (detail_action_gating.cy.js). One key per entity, matching the manifest
	in that spec. A submittable doctype returns a `draft` (docstatus 0) + `submitted`
	(docstatus 1) slot; a master returns a single `one` slot. Any slot with no record comes
	back None so the spec skips it rather than fail. Read-only; dev/test only.

	Shape, e.g.:
	    {"purchaseOrder": {"draft": "...", "submitted": "..."},
	     "machinery": {"one": "..."}, ...}
	"""
	if not (frappe.conf.developer_mode or frappe.flags.in_test):
		frappe.throw(frappe._("ensure_cypress_records is only available in developer / test mode"))

	def one(doctype, filters=None):
		return frappe.db.get_value(doctype, filters or {}, "name")

	def draft_submitted(doctype, base=None):
		base = dict(base or {})
		return {
			"draft": one(doctype, {**base, "docstatus": 0}),
			"submitted": one(doctype, {**base, "docstatus": 1}),
		}

	return {
		# Subcontract
		"subcontractorWorkOrder": draft_submitted("Subcontractor Work Order"),
		# A Draft measurement book so its Edit/Certify buttons render (Certify hides once
		# certified); None → the spec skips rather than open a certified book with no Edit.
		"measurementBook": {"one": one("Measurement Book", {"status": "Draft"})},
		"subcontractor": {"one": one("Supplier", {"supplier_group": "Subcontractor"})},
		# Procurement
		"materialRequest": draft_submitted("Material Request"),
		"purchaseOrder": draft_submitted("Purchase Order"),
		"purchaseReceipt": draft_submitted("Purchase Receipt"),
		# Material Consumption is a Stock Entry of type "Material Issue".
		"materialConsumption": draft_submitted("Stock Entry", {"stock_entry_type": "Material Issue"}),
		# Equipment
		"machinery": {"one": one("Machinery")},
		"machineryUsage": {"one": one("Machinery Usage")},
		# Estimation
		"boq": {"one": one("BOQ")},
		"assembly": {"one": one("Assembly")},
		"estimateTemplate": {"one": one("Estimate Template")},
		"rateMaster": {"one": one("Construction Rate Master")},
		# Workforce
		"fieldEmployee": {"one": one("Employee", {"is_labour": 1})},
		"crew": {"one": one("Crew")},
		"fieldAttendance": draft_submitted("Field Attendance"),
		# Project Finance
		"salesInvoice": draft_submitted("Sales Invoice"),
		"supplierBill": draft_submitted("Purchase Invoice"),
	}


# A persona an admin builds from a role BuildSuite does not ship, and configures by hand — the
# way a site would in Settings > Personas, Role Permission Manager, Workspace Structure and the
# Report's roles. custom_persona_access.cy.js proves such a user gets exactly what was configured.
CUSTOM_ROLE = "Cypress Plant Coordinator"
CUSTOM_PERSONA = "Cypress Plant Coordinator"
CUSTOM_PERSONA_USER = "cypress-plant-coordinator@buildsuite.test"
# DocPerms the admin grants the role, by doctype (ptype -> 1).
CUSTOM_DOCPERMS = {
	"Machinery": {"read": 1, "write": 1, "create": 1, "report": 1, "export": 1, "print": 1},
	"Machinery Type": {"read": 1},  # the type picker on the Machinery form
	# The company picker. Built-in roles get Company (and the other linked masters) from the
	# install-time read mirror, which covers only BuildSuite's own roles — a custom role is given it.
	"Company": {"read": 1},
	"Purchase Order": {"read": 1, "report": 1},  # the data behind the Purchase Register report
}
# Workspaces the role may see (BuildSuite Workspace -> Visible To), and the report it may open.
CUSTOM_WORKSPACES = {"equipment": "full", "procurement": "full"}
CUSTOM_REPORT = "BuildSuite Purchase Register"


@frappe.whitelist()  # nosemgrep
def ensure_cypress_custom_persona(password: str = "Cypress-Suite-2026!"):
	"""Idempotently configure the custom persona + its user for the Cypress suite. Dev/test only.

	bench --site <site> execute buildsuite_core.api.cypress_setup.ensure_cypress_custom_persona
	"""
	if not (frappe.conf.developer_mode or frappe.flags.in_test):
		frappe.throw(frappe._("ensure_cypress_custom_persona is only available in developer / test mode"))
	from frappe.permissions import add_permission, update_permission_property

	if not frappe.db.exists("Role", CUSTOM_ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": CUSTOM_ROLE, "desk_access": 1}).insert(
			ignore_permissions=True
		)

	# Role Permission Manager: what the role may do on each doctype (only this role is touched).
	for doctype, perms in CUSTOM_DOCPERMS.items():
		add_permission(doctype, CUSTOM_ROLE, 0)
		for ptype in ("read", "write", "create", "delete", "submit", "report", "export", "print"):
			update_permission_property(doctype, CUSTOM_ROLE, 0, ptype, perms.get(ptype, 0), validate=False)

	# Workspace Structure: the sidebar entries the role sees.
	for slug, access in CUSTOM_WORKSPACES.items():
		ws = frappe.get_doc("BuildSuite Workspace", slug)
		if not any(r.role == CUSTOM_ROLE for r in ws.roles):
			ws.append("roles", {"role": CUSTOM_ROLE, "access": access})
			ws.save(ignore_permissions=True)

	# The report's own roles (after the workspace, which the report's validation requires).
	report = frappe.get_doc("Report", CUSTOM_REPORT)
	if not any(r.role == CUSTOM_ROLE for r in report.roles):
		report.append("roles", {"role": CUSTOM_ROLE})
		report.save(ignore_permissions=True)

	# Settings > Personas: a persona carrying only the custom role.
	if not frappe.db.exists("Persona", CUSTOM_PERSONA):
		frappe.get_doc(
			{
				"doctype": "Persona",
				"persona_name": CUSTOM_PERSONA,
				"enabled": 1,
				"roles": [{"role": CUSTOM_ROLE}],
			}
		).insert(ignore_permissions=True)

	# A machine type the spec's Machinery record can point at.
	if not frappe.db.exists("Machinery Type", "Cypress Excavator"):
		frappe.get_doc({"doctype": "Machinery Type", "type_name": "Cypress Excavator"}).insert(
			ignore_permissions=True
		)

	if frappe.db.exists("User", CUSTOM_PERSONA_USER):
		user = frappe.get_doc("User", CUSTOM_PERSONA_USER)
		user.enabled = 1
		user.persona = CUSTOM_PERSONA
		user.first_name, user.last_name = "Casey", "Custom"
	else:
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": CUSTOM_PERSONA_USER,
				# Named apart from the persona, so the spec can tell the persona label from the name.
				"first_name": "Casey",
				"last_name": "Custom",
				"enabled": 1,
				"send_welcome_email": 0,
				"persona": CUSTOM_PERSONA,
			}
		)
	user.new_password = password
	user.flags.ignore_password_policy = True
	user.save(ignore_permissions=True)

	frappe.clear_cache()
	# Dev-only helper run via `bench execute`, which does not auto-commit.
	frappe.db.commit()  # nosemgrep
	return {
		"user": CUSTOM_PERSONA_USER,
		"persona": CUSTOM_PERSONA,
		"roles": sorted(r.role for r in frappe.get_doc("User", CUSTOM_PERSONA_USER).roles),
		"machinery_type": "Cypress Excavator",
	}


# --------------------------------------------------------------------------------------------- #
# December fixes: fixtures for boq_item_committed, field_over_receipt, po_rate_update and
# permission_gaps_ui. Each one is dev/test only, idempotent, reuses what an earlier call made, and
# keeps to its own records (named "Cypress ..."), so it never edits demo data a site relies on.
# --------------------------------------------------------------------------------------------- #


def _dev_only(fn_name):
	if not (frappe.conf.developer_mode or frappe.flags.in_test):
		frappe.throw(frappe._("{0} is only available in developer / test mode").format(fn_name))


def _default_company():
	return frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value(
		"Company", {}, "name"
	)


def _cypress_project(project_name):
	"""The fixture's own project (by name), created once in the default company."""
	existing = frappe.db.get_value("Project", {"project_name": project_name}, "name")
	if existing:
		return existing
	return (
		frappe.get_doc({"doctype": "Project", "project_name": project_name, "company": _default_company()})
		.insert(ignore_permissions=True)
		.name
	)


def _cypress_supplier():
	"""A plain (not subcontractor) supplier to order from."""
	existing = frappe.db.get_value("Supplier", {"supplier_name": "Cypress Supplier"}, "name")
	if existing:
		return existing
	return (
		frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": "Cypress Supplier",
				"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}, "name"),
				"supplier_type": "Company",
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def _cypress_item(item_code, item_name, is_stock_item=0, **extra):
	"""A purchase item the fixture owns. On a GST site it takes an HSN code from an existing item so
	india_compliance doesn't block the order. `extra` fields are kept as given on every call."""
	if frappe.db.exists("Item", item_code):
		doc = frappe.get_doc("Item", item_code)
		if any(doc.get(k) != v for k, v in extra.items()):
			doc.update(extra)
			doc.save(ignore_permissions=True)
		return doc.name
	values = {
		"doctype": "Item",
		"item_code": item_code,
		"item_name": item_name,
		"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
		"stock_uom": "Nos",
		"is_stock_item": is_stock_item,
		"is_purchase_item": 1,
		**extra,
	}
	if frappe.get_meta("Item").has_field("gst_hsn_code"):
		values["gst_hsn_code"] = frappe.db.get_value("Item", {"gst_hsn_code": ["is", "set"]}, "gst_hsn_code")
	return frappe.get_doc(values).insert(ignore_permissions=True).name


def _po_with_item(project, item_code, docstatus, extra_filters=None, rate=None):
	"""The newest Purchase Order on `project` in `docstatus` with a line for `item_code` (at
	`rate`, when given: a spec that submits a draft must not get that order back as "the
	submitted one" at the other rate)."""
	line_filters = {"item_code": item_code, "parenttype": "Purchase Order"}
	if rate is not None:
		line_filters["rate"] = rate
	parents = frappe.get_all("Purchase Order Item", filters=line_filters, pluck="parent")
	if not parents:
		return None
	return frappe.db.get_value(
		"Purchase Order",
		{"name": ["in", parents], "project": project, "docstatus": docstatus, **(extra_filters or {})},
		"name",
		order_by="creation desc",
	)


def _new_po(project, lines, submit=False):
	"""A draft (or, with submit, a submitted) Purchase Order through the SPA's own save path."""
	from frappe.utils import add_days, nowdate

	from buildsuite_core.api.procurement_docs import save_purchase_order

	out = save_purchase_order(
		supplier=_cypress_supplier(),
		project=project,
		schedule_date=add_days(nowdate(), 7),
		items=frappe.as_json(lines),
		taxes=[],
	)
	if submit:
		frappe.get_doc("Purchase Order", out["name"]).submit()
	return out["name"]


BOQ_COMMITTED_PROJECT = "Cypress BOQ Committed"
BOQ_GROUP_CODE = "A"
BOQ_ITEM_CODE = "A.5"


@frappe.whitelist()
def ensure_cypress_boq_committed():
	"""An approved BOQ (group A, item A.5) on its own project, and ONE submitted Purchase Order with
	a line coded to item A.5 and a line coded to group A only (boq_item_committed.cy.js).

	Returns {boq, project, purchase_order, group_code, item_code, item_line: {item_name, amount},
	group_line: {item_name, amount}}, the line amounts read off the order itself. None if it couldn't
	provision (the spec skips). Dev/test only."""
	_dev_only("ensure_cypress_boq_committed")
	try:
		project = _cypress_project(BOQ_COMMITTED_PROJECT)
		boq = frappe.db.get_value("BOQ", {"project": project}, "name")
		if not boq:
			boq = (
				frappe.get_doc(
					{
						"doctype": "BOQ",
						"project": project,
						"title": BOQ_COMMITTED_PROJECT,
						"status": "Approved",
						"approved_by": frappe.session.user,
						"approved_date": frappe.utils.today(),
					}
				)
				.insert(ignore_permissions=True)
				.name
			)
		elif frappe.db.get_value("BOQ", boq, "status") != "Approved":
			doc = frappe.get_doc("BOQ", boq)
			doc.status = "Approved"
			doc.save(ignore_permissions=True)

		group = frappe.db.get_value("BOQ Group", {"boq": boq, "code": BOQ_GROUP_CODE}, "name")
		if not group:
			group = (
				frappe.get_doc(
					{
						"doctype": "BOQ Group",
						"boq": boq,
						"code": BOQ_GROUP_CODE,
						"group_name": "Cypress civil works",
						"idx_order": 1,
					}
				)
				.insert(ignore_permissions=True)
				.name
			)
		if not frappe.db.exists("BOQ Item", {"boq": boq, "code": BOQ_ITEM_CODE}):
			frappe.get_doc(
				{
					"doctype": "BOQ Item",
					"boq": boq,
					"boq_group": group,
					"code": BOQ_ITEM_CODE,
					"description": "Cypress blockwork",
					"unit": "Nos",
					"planned_qty": 10,
					"rate": 50,
					"planned_amount": 500,
				}
			).insert(ignore_permissions=True)

		on_item = _cypress_item("CYPRESS-BOQ-ITEM-CODED", "Cypress item-coded material")
		on_group = _cypress_item("CYPRESS-BOQ-GROUP-CODED", "Cypress group-coded material")
		po = _po_with_item(project, on_item, 1)
		if not po:
			po = _new_po(
				project,
				[
					{
						"item_code": on_item,
						"qty": 3,
						"rate": 100,
						"cost_code": {
							"type": "item",
							"group_code": BOQ_GROUP_CODE,
							"item_code": BOQ_ITEM_CODE,
							"label": f"{BOQ_ITEM_CODE} · Cypress blockwork",
						},
					},
					{
						"item_code": on_group,
						"qty": 1,
						"rate": 40,
						"cost_code": {
							"type": "group",
							"group_code": BOQ_GROUP_CODE,
							"label": f"{BOQ_GROUP_CODE} · Cypress civil works",
						},
					},
				],
				submit=True,
			)
		lines = {
			r.item_code: r
			for r in frappe.get_all(
				"Purchase Order Item",
				filters={"parent": po},
				fields=["item_code", "item_name", "amount"],
			)
		}
		frappe.db.commit()  # nosemgrep
		return {
			"boq": boq,
			"project": project,
			"purchase_order": po,
			"group_code": BOQ_GROUP_CODE,
			"item_code": BOQ_ITEM_CODE,
			"item_line": {"item_name": lines[on_item].item_name, "amount": lines[on_item].amount},
			"group_line": {"item_name": lines[on_group].item_name, "amount": lines[on_group].amount},
		}
	except Exception:
		frappe.db.rollback()
		return None


FIELD_RECEIPT_PROJECT = "Cypress Field Receipt"
FIELD_RECEIPT_QTY = 10


@frappe.whitelist()
def ensure_cypress_field_receipt():
	"""A submitted Purchase Order, nothing received yet, for 10 of a stock item and 10 of a
	non-stock item on its own project (field_over_receipt.cy.js). The stock item carries no
	allowance of its own, so Stock Settings' allowance applies (set it with
	cypress_over_receipt_settings).

	Returns {project, purchase_order, qty, stock_item: {item_code, item_name}, non_stock_item:
	{...}}, or None if it couldn't provision (the spec skips). Dev/test only."""
	_dev_only("ensure_cypress_field_receipt")
	try:
		project = _cypress_project(FIELD_RECEIPT_PROJECT)
		stock = _cypress_item(
			"CYPRESS-FIELD-STOCK", "Cypress stock cement", is_stock_item=1, over_delivery_receipt_allowance=0
		)
		service = _cypress_item("CYPRESS-FIELD-SERVICE", "Cypress site service", is_stock_item=0)
		po = _po_with_item(
			project,
			stock,
			1,
			{"per_received": 0, "status": ["not in", ["On Hold", "Closed", "Completed"]]},
		)
		if not po:
			po = _new_po(
				project,
				[
					{"item_code": stock, "qty": FIELD_RECEIPT_QTY, "rate": 10},
					{"item_code": service, "qty": FIELD_RECEIPT_QTY, "rate": 10},
				],
				submit=True,
			)
		frappe.db.commit()  # nosemgrep
		return {
			"project": project,
			"purchase_order": po,
			"qty": FIELD_RECEIPT_QTY,
			"stock_item": {
				"item_code": stock,
				"item_name": frappe.db.get_value("Item", stock, "item_name"),
			},
			"non_stock_item": {
				"item_code": service,
				"item_name": frappe.db.get_value("Item", service, "item_name"),
			},
		}
	except Exception:
		frappe.db.rollback()
		return None


@frappe.whitelist()
def cypress_over_receipt_settings(allowance: float = 0, role: str | None = None):
	"""Set Stock Settings' over-receipt allowance (%) and over-receive role, and return the values
	they had, so the spec puts them back in its `after`. Call it again with the returned values to
	restore. Dev/test only."""
	_dev_only("cypress_over_receipt_settings")
	previous = {
		"allowance": frappe.utils.flt(
			frappe.db.get_single_value("Stock Settings", "over_delivery_receipt_allowance", cache=False)
		),
		"role": frappe.db.get_single_value(
			"Stock Settings", "role_allowed_to_over_deliver_receive", cache=False
		)
		or "",
	}
	frappe.db.set_single_value(
		"Stock Settings",
		{
			"over_delivery_receipt_allowance": frappe.utils.flt(allowance),
			"role_allowed_to_over_deliver_receive": role or None,
		},
	)
	frappe.clear_document_cache("Stock Settings", "Stock Settings")
	frappe.db.commit()  # nosemgrep
	return previous


RATE_UPDATE_PROJECT = "Cypress Rate Update"
RATE_MASTER_CODE = "CY-RATE-PO"
RATE_BASE = 100
RATE_DRAFT_PO = 120
RATE_SUBMITTED_PO = 130


@frappe.whitelist()
def ensure_cypress_po_rate_update():
	"""A Rate Master at 100, an item linked to it, and two Purchase Orders on their own project
	with that item: a DRAFT at 120 and a SUBMITTED one at 130 (po_rate_update.cy.js). The Cypress
	QS (who reads only their projects' orders) and Procurement Officer (who submits the draft) are
	put on the project's team.

	Every call puts the Rate Master back to 100 (a spec confirming an update moves it), and makes a
	new draft once the last one was submitted. Returns {rate_master, item_code, base_rate, draft,
	draft_rate, submitted, submitted_rate}; a slot that couldn't be provisioned is None (the spec
	skips that test). Dev/test only."""
	_dev_only("ensure_cypress_po_rate_update")
	out = {
		"rate_master": None,
		"item_code": None,
		"base_rate": RATE_BASE,
		"draft": None,
		"draft_rate": RATE_DRAFT_PO,
		"submitted": None,
		"submitted_rate": RATE_SUBMITTED_PO,
	}
	try:
		if frappe.db.exists("Construction Rate Master", RATE_MASTER_CODE):
			rm = frappe.get_doc("Construction Rate Master", RATE_MASTER_CODE)
			if frappe.utils.flt(rm.current_rate) != RATE_BASE:
				rm.current_rate = RATE_BASE
				rm.save(ignore_permissions=True)
		else:
			frappe.get_doc(
				{
					"doctype": "Construction Rate Master",
					"rate_code": RATE_MASTER_CODE,
					"rate_name": "Cypress PO rate",
					"category": "Material",
					"uom": "Nos",
					"current_rate": RATE_BASE,
				}
			).insert(ignore_permissions=True)
		out["rate_master"] = RATE_MASTER_CODE
		item = _cypress_item(
			"CYPRESS-RATE-ITEM", "Cypress rated material", custom_rate_master=RATE_MASTER_CODE
		)
		out["item_code"] = item
		project = _cypress_project(RATE_UPDATE_PROJECT)
		# The QS reads the orders of their own projects only: put the Cypress QS on this one. A
		# project with a team lets only its members take the order's team-scoped workflow steps,
		# so the Cypress Procurement Officer, who submits the draft, goes on it too.
		from buildsuite_core.utils.project import _ensure_team_member

		for persona in ("qs", "procurement"):
			_ensure_team_member(project, CYPRESS_USERS[persona][0])
		frappe.db.commit()  # nosemgrep
	except Exception:
		frappe.db.rollback()
		return out

	# Each order on its own, so a site that refuses to submit still gets the draft.
	try:
		out["draft"] = _po_with_item(project, item, 0, rate=RATE_DRAFT_PO) or _new_po(
			project, [{"item_code": item, "qty": 2, "rate": RATE_DRAFT_PO}]
		)
		frappe.db.commit()  # nosemgrep
	except Exception:
		frappe.db.rollback()
	try:
		out["submitted"] = _po_with_item(
			project,
			item,
			1,
			{"status": ["not in", ["On Hold", "Closed"]]},
			rate=RATE_SUBMITTED_PO,
		) or _new_po(project, [{"item_code": item, "qty": 2, "rate": RATE_SUBMITTED_PO}], submit=True)
		frappe.db.commit()  # nosemgrep
	except Exception:
		frappe.db.rollback()
	return out


# A user who may create a Project but not a Customer (permission_gaps_ui.cy.js). No shipped persona
# fits: every persona that creates projects also creates customers. So, as with the custom persona
# above, a test-only role is configured the way a site admin would, touching only that role.
PROJECT_CREATOR_ROLE = "Cypress Project Creator"
PROJECT_CREATOR_PERSONA = "Cypress Project Creator"
PROJECT_CREATOR_USER = "cypress-project-creator@buildsuite.test"
PROJECT_CREATOR_DOCPERMS = {
	"Project": {"read": 1, "write": 1, "create": 1, "report": 1},
	# The new-project form's pickers.
	"Customer": {"read": 1},
	"Company": {"read": 1},
	"Project Type": {"read": 1},
	"Project Category": {"read": 1},
}


@frappe.whitelist()  # nosemgrep
def ensure_cypress_project_creator(password: str = "Cypress-Suite-2026!"):
	"""Idempotently configure the "Cypress Project Creator" role, persona and user: Project create
	without Customer create. Returns {user, persona, roles}. Dev/test only."""
	_dev_only("ensure_cypress_project_creator")
	from frappe.permissions import add_permission, update_permission_property

	if not frappe.db.exists("Role", PROJECT_CREATOR_ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": PROJECT_CREATOR_ROLE, "desk_access": 1}).insert(
			ignore_permissions=True
		)
	for doctype, perms in PROJECT_CREATOR_DOCPERMS.items():
		add_permission(doctype, PROJECT_CREATOR_ROLE, 0)
		for ptype in ("read", "write", "create", "delete", "submit", "report", "export", "print"):
			update_permission_property(
				doctype, PROJECT_CREATOR_ROLE, 0, ptype, perms.get(ptype, 0), validate=False
			)

	if not frappe.db.exists("Persona", PROJECT_CREATOR_PERSONA):
		frappe.get_doc(
			{
				"doctype": "Persona",
				"persona_name": PROJECT_CREATOR_PERSONA,
				"enabled": 1,
				"roles": [{"role": PROJECT_CREATOR_ROLE}],
			}
		).insert(ignore_permissions=True)

	if frappe.db.exists("User", PROJECT_CREATOR_USER):
		user = frappe.get_doc("User", PROJECT_CREATOR_USER)
		user.enabled = 1
		user.persona = PROJECT_CREATOR_PERSONA
	else:
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": PROJECT_CREATOR_USER,
				"first_name": "Cypress",
				"last_name": "Project Creator",
				"enabled": 1,
				"send_welcome_email": 0,
				"persona": PROJECT_CREATOR_PERSONA,
			}
		)
	user.new_password = password
	user.flags.ignore_password_policy = True
	user.save(ignore_permissions=True)

	frappe.clear_cache()
	# Dev-only helper also run via `bench execute`, which does not auto-commit.
	frappe.db.commit()  # nosemgrep
	return {
		"user": PROJECT_CREATOR_USER,
		"persona": PROJECT_CREATOR_PERSONA,
		"roles": sorted(r.role for r in frappe.get_doc("User", PROJECT_CREATOR_USER).roles),
	}

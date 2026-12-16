# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Work Order Register — every subcontractor work order across projects, with committed value
and % billed to date. A Script Report so its conditions bind only when a filter is set (Frappe
runs with empty filters on page load). All filters are optional — the register spans projects."""

import frappe
from frappe import _

from buildsuite_core.permissions.work_order import can_read_rates


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = [
		{
			"label": _("WO"),
			"fieldname": "work_order",
			"fieldtype": "Link",
			"options": "Subcontractor Work Order",
			"width": 160,
		},
		# Subcontractor / Project show the NAME (plain text) — only the WO is a link, per the
		# prototype registers.
		{"label": _("Subcontractor"), "fieldname": "subcontractor", "fieldtype": "Data", "width": 180},
		{"label": _("Project"), "fieldname": "project", "fieldtype": "Data", "width": 180},
		{"label": _("Date"), "fieldname": "date", "fieldtype": "Date", "width": 100},
		{"label": _("Type"), "fieldname": "delivery_type", "fieldtype": "Data", "width": 110},
		{"label": _("Value"), "fieldname": "total_value", "fieldtype": "Currency", "width": 130},
		{"label": _("% Billed"), "fieldname": "percent_billed", "fieldtype": "Percent", "width": 100},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 110},
	]

	conditions = ""
	if filters.get("subcontractor"):
		conditions += " AND wo.subcontractor = %(subcontractor)s"
	if filters.get("project"):
		conditions += " AND wo.project = %(project)s"
	if filters.get("from_date"):
		conditions += " AND wo.date >= %(from_date)s"
	if filters.get("to_date"):
		conditions += " AND wo.date <= %(to_date)s"

	data = frappe.db.sql(
		"""
		SELECT wo.name AS work_order, sup.supplier_name AS subcontractor,
			prj.project_name AS project, wo.date, wo.delivery_type, wo.total_value,
			-- Status is derived from docstatus. The legacy `status` column is stale (it reads
			-- 'Draft' even for submitted WOs), so filtering/showing it dropped most of the register.
			CASE wo.docstatus WHEN 1 THEN 'Submitted' WHEN 2 THEN 'Cancelled' ELSE 'Draft' END AS status,
			LEAST(100, ROUND(IFNULL(
				(SELECT SUM(sb.gross) FROM `tabSubcontractor Bill` sb
					WHERE sb.work_order = wo.name AND sb.docstatus = 1), 0)
				/ NULLIF(wo.total_value, 0) * 100, 1)) AS percent_billed
		FROM `tabSubcontractor Work Order` wo
		LEFT JOIN `tabSupplier` sup ON sup.name = wo.subcontractor
		LEFT JOIN `tabProject` prj ON prj.name = wo.project
		-- docstatus = 1 is every submitted (non-draft) work order; that is the register's scope.
		WHERE wo.docstatus = 1 """
		+ conditions
		+ """
		ORDER BY wo.date DESC, wo.name DESC
		""",
		filters,
		as_dict=True,
	)
	if not can_read_rates():
		# The site team read work orders without their money (permissions/work_order): no Value.
		columns = [c for c in columns if c["fieldname"] != "total_value"]
		for row in data:
			row.pop("total_value", None)
	return columns, data

"""Measurement Book.subcontractor_name is new: it is fetched from the work order so the list can
show who the work order is with. A measurement book made before it takes its work order's
subcontractor name. Only empty values are filled; nothing else changes."""

import frappe


def execute():
	if not frappe.db.has_column("Measurement Book", "subcontractor_name"):
		return
	frappe.db.sql(
		"""
		update `tabMeasurement Book` mb
		join `tabSubcontractor Work Order` wo on wo.name = mb.work_order
		set mb.subcontractor_name = wo.subcontractor_name
		where ifnull(mb.subcontractor_name, '') = ''
			and ifnull(wo.subcontractor_name, '') != ''
		"""
	)

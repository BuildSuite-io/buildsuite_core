# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import cint, flt

from buildsuite_core.buildsuite_core.doctype.boq_item.boq_item import roll_up_item_rate


class BOQSubItem(Document):
	def validate(self):
		# The rate + native unit are a SNAPSHOT of the Rate Master, not a live link: copied when the
		# link is first made or changed, never on later saves, so editing a quantity can't silently
		# reprice the line. A revision / clone copies its source rows' snapshot (flags.keep_snapshot_rate),
		# and "Refresh rates" (api.boq.refresh_rates) is the explicit way to take the current rates.
		# Each component keeps its OWN unit (bag / litre / day…), distinct from the parent BOQ item's
		# UOM that its coefficient converts to.
		if (
			self.rate_master
			and not self.flags.keep_snapshot_rate
			and (
				self.is_new()
				or self.has_value_changed("rate_master")
				or self.has_value_changed("rate_overridden")
			)
		):
			self._snapshot_rate_master()
		self.coefficient = flt(self.qty_per_unit)
		self.amount = flt(self.qty_per_unit) * flt(self.rate)

		# Inherit the parent item's WP / cost-head stamps when not explicitly set.
		if self.boq_item and (not self.work_package or not self.cost_head):
			parent = frappe.db.get_value(
				"BOQ Item", self.boq_item, ["work_package", "cost_head"], as_dict=True
			)
			if parent:
				self.work_package = self.work_package or parent.work_package
				self.cost_head = self.cost_head or parent.cost_head

	def _snapshot_rate_master(self):
		"""Copy the linked Rate Master's unit, and its current rate unless the rate is overridden
		(``rate_overridden``). An app may override this method (extend_doctype_class) to take the
		rate from somewhere else; Core calls it when the link is made or changed and on Refresh rates."""
		rm = frappe.db.get_value(
			"Construction Rate Master", self.rate_master, ["current_rate", "uom"], as_dict=True
		)
		if not rm:
			return
		self.uom = rm.uom
		if not cint(self.rate_overridden):
			self.rate = rm.current_rate or 0

	def _roll_up_parent(self):
		"""Refresh the parent item's rate from its current sub-items — unless the
		parent is itself being deleted (its own on_trash recomputes the BOQ)."""
		if not self.boq_item:
			return
		if frappe.flags.get("boq_item_deleting") == self.boq_item:
			return
		roll_up_item_rate(self.boq_item)

	def on_update(self):
		# Runs on insert too (Frappe calls on_update after after_insert), so one roll-up per save.
		self._roll_up_parent()

	def after_delete(self):
		self._roll_up_parent()

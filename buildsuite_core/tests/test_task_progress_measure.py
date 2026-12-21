# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Task progress in a quantity (utils/progress_measure.py, prototype S509/S514/S519).

An Activity task may be measured in a unit (m³, m) with a total, set on the task only. A progress
entry then records the quantity done so far and its percentage follows. Percentage or unit change
only while progress is zero; the total can be corrected later, but not below what is done.
"""

import frappe
from frappe.utils import today

from buildsuite_core.api import field_tasks
from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils.progress_measure import pct_from_qty

ENTRY = "Task Progress Entry"


class _MeasureBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.m3 = self._uom("m3")
		self.m = self._uom("m")
		self.project = self._make_project(company=self.company).name

	def _uom(self, symbol):
		name = f"UAT {symbol} {self._n}"
		frappe.get_doc({"doctype": "UOM", "uom_name": name}).insert(ignore_permissions=True)
		return name

	def _task(self, uom=None, total=0, task_type="Activity"):
		return frappe.get_doc(
			{
				"doctype": "Task",
				"subject": f"UAT slab {frappe.generate_hash(length=4)}",
				"project": self.project,
				"type": task_type,
				"progress_uom": uom,
				"progress_total_qty": total,
			}
		).insert(ignore_permissions=True)

	def _file(self, task, qty=None, pct=None, blocker=0):
		values = {"doctype": ENTRY, "task": task, "entry_date": today(), "blocker": blocker}
		if blocker:
			values["blocker_detail"] = "Rain"
		if qty is not None:
			values["progress_qty"] = qty
		if pct is not None:
			values["cumulative_progress"] = pct
		return frappe.get_doc(values).insert(ignore_permissions=True)

	def _progress(self, task):
		return frappe.db.get_value("Task", task, ["progress", "task_status"], as_dict=True)


class TestTheTaskMeasure(_MeasureBase):
	def test_a_task_is_in_percent_by_default(self):
		task = self._task()
		self.assertFalse(task.progress_uom)
		entry = self._file(task.name, pct=40)
		self.assertEqual((entry.cumulative_progress, entry.progress_qty), (40, 0))

	def test_only_an_activity_takes_a_unit(self):
		task = self._task(self.m3, 420, task_type="Milestone")
		self.assertEqual((task.progress_uom, task.progress_total_qty), (None, 0))

	def test_a_unit_needs_a_total(self):
		self.assertRaises(frappe.ValidationError, self._task, self.m3, 0)

	def test_a_total_needs_a_unit(self):
		self.assertRaises(frappe.ValidationError, self._task, None, 420)


class TestEntriesInAQuantity(_MeasureBase):
	def test_the_quantity_done_sets_the_percentage(self):
		task = self._task(self.m3, 420)
		entry = self._file(task.name, qty=315)
		self.assertEqual((entry.cumulative_progress, entry.progress_uom), (75, self.m3))
		self.assertEqual(self._progress(task.name).progress, 75)

	def test_a_client_that_sends_only_the_percentage_still_files(self):
		entry = self._file(self._task(self.m3, 420).name, pct=50)
		self.assertEqual((entry.progress_qty, entry.cumulative_progress), (210, 50))

	def test_more_than_the_total_is_refused(self):
		task = self._task(self.m3, 420)
		self.assertRaises(frappe.ValidationError, self._file, task.name, qty=421)

	def test_the_whole_total_completes_the_task(self):
		task = self._task(self.m3, 420)
		self._file(task.name, qty=420)
		self.assertEqual(tuple(self._progress(task.name).values()), (100, "Completed"))

	def test_nearly_the_whole_total_is_not_complete(self):
		self.assertLess(pct_from_qty(419.99, 420), 100)
		self.assertGreater(pct_from_qty(0.001, 420), 0)

	def test_an_entry_must_add_to_the_quantity(self):
		task = self._task(self.m3, 420)
		self._file(task.name, qty=100)
		self.assertRaises(frappe.ValidationError, self._file, task.name, qty=100)
		self.assertRaises(frappe.ValidationError, self._file, task.name, qty=90)
		self.assertEqual(self._file(task.name, qty=150).cumulative_progress, pct_from_qty(150, 420))

	def test_editing_the_quantity_moves_the_task(self):
		task = self._task(self.m3, 420)
		entry = self._file(task.name, qty=315)
		entry.progress_qty = 210
		entry.save(ignore_permissions=True)
		self.assertEqual((entry.cumulative_progress, self._progress(task.name).progress), (50, 50))


class TestTheLock(_MeasureBase):
	def test_the_unit_can_change_while_progress_is_zero(self):
		task = self._task(self.m3, 420)
		entry = self._file(task.name, qty=0, blocker=1)  # a blocked day records nothing
		task.reload()
		task.progress_uom, task.progress_total_qty = self.m, 3200
		task.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value(ENTRY, entry.name, "progress_uom"), self.m)

	def test_percent_can_become_a_unit_while_progress_is_zero(self):
		task = self._task()
		task.progress_uom, task.progress_total_qty = self.m, 3200
		task.save(ignore_permissions=True)
		self.assertEqual(self._file(task.name, qty=800).cumulative_progress, 25)

	def test_the_unit_is_fixed_once_progress_is_recorded(self):
		task = self._task(self.m3, 420)
		self._file(task.name, qty=10)
		task.progress_uom = self.m
		self.assertRaises(frappe.ValidationError, task.save, ignore_permissions=True)

	def test_a_unit_cannot_go_back_to_percent_once_progress_is_recorded(self):
		task = self._task(self.m3, 420)
		self._file(task.name, qty=10)
		task.progress_uom, task.progress_total_qty = None, 0
		self.assertRaises(frappe.ValidationError, task.save, ignore_permissions=True)

	def test_a_percent_task_with_progress_cannot_take_a_unit(self):
		task = self._task()
		self._file(task.name, pct=20)
		task.progress_uom, task.progress_total_qty = self.m3, 420
		self.assertRaises(frappe.ValidationError, task.save, ignore_permissions=True)


class TestCorrectingTheTotal(_MeasureBase):
	def test_the_total_cannot_go_below_what_is_done(self):
		task = self._task(self.m3, 420)
		self._file(task.name, qty=315)
		task.progress_total_qty = 300
		self.assertRaises(frappe.ValidationError, task.save, ignore_permissions=True)

	def test_a_new_total_works_the_percentages_out_again(self):
		task = self._task(self.m3, 420)
		first = self._file(task.name, qty=210)
		self._file(task.name, qty=315)
		task.reload()
		task.progress_total_qty = 630
		task.save(ignore_permissions=True)
		self.assertEqual(
			frappe.db.get_value(ENTRY, first.name, "cumulative_progress"), pct_from_qty(210, 630)
		)
		self.assertEqual(self._progress(task.name).progress, 50)

	def test_a_bigger_total_reopens_a_completed_task(self):
		task = self._task(self.m3, 420)
		self._file(task.name, qty=420)
		task.reload()
		task.progress_total_qty = 840
		task.save(ignore_permissions=True)
		self.assertEqual(tuple(self._progress(task.name).values()), (50, "In Progress"))

	def test_a_total_cut_to_what_is_done_completes_the_task(self):
		task = self._task(self.m3, 420)
		self._file(task.name, qty=315)
		task.reload()
		task.progress_total_qty = 315
		task.save(ignore_permissions=True)
		self.assertEqual(tuple(self._progress(task.name).values()), (100, "Completed"))


class TestTheFieldApp(_MeasureBase):
	def test_the_task_carries_its_unit_total_and_quantity_done(self):
		task = self._task(self.m3, 420)
		self._file(task.name, qty=315)
		out = field_tasks.get_task(task.name)
		self.assertEqual(
			(out["progress_uom"], out["progress_total_qty"], out["progress_qty"], out["measure_locked"]),
			(self.m3, 420, 315, 1),
		)

	def test_a_percent_task_has_no_unit(self):
		out = field_tasks.get_task(self._task().name)
		self.assertEqual((out["progress_uom"], out["progress_qty"], out["measure_locked"]), (None, None, 0))

# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

from collections import Counter

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from buildsuite_core.utils.daily_hours import validate_attendance_hours
from buildsuite_core.utils.full_day import get_full_day_hours, regular_hours_for
from buildsuite_core.utils.project import anchor_company_to_project

# --- tunables: move to a Settings doctype when the client asks ---
DAYS_PER_MONTH = 30
MAX_OT_HOURS_PER_DAY = 16

# Rows above this count are processed in a background job on submit/cancel.
ENQUEUE_THRESHOLD = 25

# Field on the register doctypes that links back to Field Attendance.
REGISTER_SOURCE_FIELD = "field_attendance"

# Fieldname holding hours on Overtime Attendance Register.
OT_HOURS_FIELD = "overtime_hours"

# Field Attendance status -> Labour Attendance Register status
STATUS_MAP = {
	"Present": "Full Day",
	"Half Day": "Half Day",
	"Absent": "Absent",
}

# Statuses that may carry overtime hours
OT_ALLOWED_STATUSES = ("Present", "Half Day", "Overtime Only")

# Share of the daily wage each status earns — mirrors
# LabourAttendanceRegister.update_daily_wages().
WAGE_FACTOR = {"Present": 1.0, "Half Day": 0.5}


def sheet_labour_cost(doc):
	"""Each row's daily share plus its overtime.

	From the rows, not the registers: those only exist after submit, so a draft
	would report a zero that reads as "this cost nothing".
	"""
	return sum(
		flt(row.labour_rate) * WAGE_FACTOR.get(row.status, 0.0)
		+ flt(row.overtime_rate) * flt(row.overtime_hours)
		for row in doc.employee_list
	)


def row_wage(row):
	"""What one row pays: its daily share plus its overtime."""
	return flt(row.labour_rate) * WAGE_FACTOR.get(row.status, 0.0) + flt(row.overtime_rate) * flt(
		row.overtime_hours
	)


def uncoded_wage(doc):
	"""Wages on rows with no cost code. Their registers are created but do not post to the
	BOQ Actual, so the user is told how much that is."""
	return sum(row_wage(r) for r in doc.employee_list if not (r.cost_code_group or r.cost_code_item))


COST_CODE_FIELDS = ("cost_code_type", "cost_code_group", "cost_code_item", "cost_code_label")


def _clear_cost_code(obj):
	for f in COST_CODE_FIELDS:
		obj.set(f, "")


def _apply_cost_code(obj, codes, where):
	"""Check a header or row cost code against the project's estimate and fill in its
	type and label. An empty code stays empty (uncoded)."""
	if not (obj.cost_code_group or obj.cost_code_item):
		_clear_cost_code(obj)
		return

	is_item = bool(obj.cost_code_item)
	for c in codes:
		if is_item and c["type"] == "Item" and c["item_code"] == obj.cost_code_item:
			break
		if not is_item and c["type"] == "Group" and c["group_code"] == obj.cost_code_group:
			break
	else:
		frappe.throw(
			_("{0}: cost code {1} is not in the approved estimate of this project.").format(
				where, obj.cost_code_item or obj.cost_code_group
			)
		)
	obj.cost_code_type = "Item" if is_item else "Group"
	obj.cost_code_group = c["group_code"]
	obj.cost_code_item = c["item_code"] if is_item else ""
	obj.cost_code_label = c["label"]


class FieldAttendance(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from buildsuite_core.buildsuite_core.doctype.field_attendance_employee.field_attendance_employee import (
			FieldAttendanceEmployee,
		)

		amended_from: DF.Link | None
		comments: DF.SmallText | None
		cost_code_group: DF.Data | None
		cost_code_item: DF.Data | None
		cost_code_label: DF.Data | None
		cost_code_type: DF.Literal["", "Group", "Item"]
		crew: DF.Link | None
		date: DF.Date
		employee_list: DF.Table[FieldAttendanceEmployee]
		employees_count: DF.Int
		full_day_hours: DF.Float
		naming_series: DF.Literal["HR-FA-.YYYY.-"]
		overtime_hours: DF.Float
		project: DF.Link
		project_name: DF.Data | None
		status: DF.Literal["", "Present", "Half Day", "Absent", "Overtime Only"]
		task: DF.Link | None
	# end: auto-generated types

	def validate(self):
		anchor_company_to_project(self)
		self.set_full_day_hours()

		self.validate_rows_present()
		self.validate_task_project()
		self.validate_cost_codes()

		self.employees_count = len(self.employee_list)

		emp_map = self.get_employee_map()
		leave_map = self.get_leave_map()
		la_map, ot_map = self.get_register_maps()
		structure_cache = {}
		# The sheet's own (draft: just set; submitted: frozen) full day prices a salaried overtime hour.
		full_day_hours = self.full_day_hours or get_full_day_hours(self.project, self.company)

		# Workers already marked enough for the day (on another submitted sheet) are all named
		# together, one line each starting with the worker's name, so one save shows every clash.
		clashes = []
		for row in self.employee_list:
			emp = emp_map.get(row.employee)
			if not emp:
				frappe.throw(_("Row {0}: Employee {1} not found.").format(row.idx, row.employee))

			emp_name = emp.employee_name or row.employee

			self.validate_employee_active(emp, emp_name)
			self.validate_joining_date(emp, emp_name)
			self.validate_not_on_leave(row.employee, emp_name, leave_map)
			self.validate_overtime_hours(row, emp_name)
			clash = self.register_clash(
				row,
				emp_name,
				la_map.get(row.employee, []),
				ot_map.get(row.employee, []),
			)
			if clash:
				clashes.append(clash)
				continue
			row.labour_rate, row.overtime_rate = get_employee_rates(
				emp, self.date, structure_cache, full_day_hours
			)
		if clashes:
			frappe.throw(
				"<br>".join(clashes),
				title=_("Already marked for {0}").format(frappe.format(self.date, "Date")),
			)

	def set_full_day_hours(self):
		"""The sheet's full day, from the helper (project -> company -> default). Set while the sheet
		is a draft and once more just before submit; after that it is never touched, so a later change
		to the company or project cannot rewrite what the sheet and its registers were made with."""
		if self.docstatus == 0:
			self.full_day_hours = get_full_day_hours(self.project, self.company)

	def before_submit(self):
		# By now docstatus is already 1, so set it directly: this is the last moment it may change.
		self.full_day_hours = get_full_day_hours(self.project, self.company)
		validate_attendance_hours(self)

	# ------------------------------------------------------------------
	# submit / cancel
	# ------------------------------------------------------------------

	def on_submit(self):
		if len(self.employee_list) > ENQUEUE_THRESHOLD:
			frappe.enqueue(
				create_registers,
				queue="long",
				timeout=1500,
				enqueue_after_commit=True,
				doc_name=self.name,
			)
			frappe.msgprint(
				_("Attendance registers are being created in the background."),
				indicator="blue",
				alert=True,
			)
		else:
			create_registers(self.name)

	def on_cancel(self):
		if len(self.employee_list) > ENQUEUE_THRESHOLD:
			frappe.enqueue(
				cancel_registers,
				queue="long",
				timeout=1500,
				enqueue_after_commit=True,
				doc_name=self.name,
			)
			frappe.msgprint(
				_("Attendance registers are being cancelled in the background."),
				indicator="blue",
				alert=True,
			)
		else:
			cancel_registers(self.name)

	# ------------------------------------------------------------------
	# row / list level
	# ------------------------------------------------------------------

	def validate_cost_codes(self):
		"""Header and row codes must come from the project's approved estimate. Changing the
		project drops them: a code belongs to one project's estimate."""
		before = self.get_doc_before_save()
		if before and before.project != self.project:
			_clear_cost_code(self)
			for row in self.employee_list:
				_clear_cost_code(row)

		coded = [o for o in [self, *self.employee_list] if o.cost_code_group or o.cost_code_item]
		if not coded:
			return

		from buildsuite_core.api.subcontract import get_project_cost_codes

		codes = get_project_cost_codes(self.project)
		for obj in coded:
			_apply_cost_code(obj, codes, _("Row {0}").format(obj.idx) if obj is not self else _("Header"))
		for row in self.employee_list:
			if not (row.cost_code_group or row.cost_code_item):
				_clear_cost_code(row)

	def validate_task_project(self):
		if not (self.task and self.project):
			return

		if frappe.db.get_value("Task", self.task, "project") != self.project:
			frappe.throw(_("Task {0} does not belong to project {1}.").format(self.task, self.project))

	def validate_rows_present(self):
		if not self.employee_list:
			frappe.throw(_("Employee list cannot be empty."))

		emp_ids = []
		for row in self.employee_list:
			if not row.employee:
				frappe.throw(_("Row {0}: Employee is required.").format(row.idx))

			if not row.status:
				frappe.throw(_("Row {0}: Attendance status is required.").format(row.idx))

			if row.status == "Overtime Only" and flt(row.overtime_hours) <= 0:
				frappe.throw(
					_("Row {0}: Overtime hours are required when status is Overtime Only.").format(row.idx)
				)

			emp_ids.append(row.employee)

		dupes = [e for e, count in Counter(emp_ids).items() if count > 1]
		if dupes:
			frappe.throw(_("The same employee appears more than once: {0}").format(", ".join(dupes)))

	# ------------------------------------------------------------------
	# batch lookups - one query each instead of one per row
	# ------------------------------------------------------------------

	def employee_ids(self):
		return list({row.employee for row in self.employee_list if row.employee})

	def get_employee_map(self):
		emp_ids = self.employee_ids()
		if not emp_ids:
			return {}

		fields = [
			"name",
			"employee_name",
			"status",
			"date_of_joining",
			"custom_wage",
			"custom_wage_for_overtime",
		]
		if "buildsuite_hr" in frappe.get_installed_apps():
			fields.append("custom_labour_wage_type")

		return {
			d.name: d for d in frappe.get_all("Employee", filters={"name": ["in", emp_ids]}, fields=fields)
		}

	def get_leave_map(self):
		"""employee -> True if on approved leave on self.date."""
		if "hrms" not in frappe.get_installed_apps():
			return {}

		emp_ids = self.employee_ids()
		if not emp_ids:
			return {}

		on_leave = frappe.get_all(
			"Leave Application",
			filters={
				"employee": ["in", emp_ids],
				"status": "Approved",
				"docstatus": 1,
				"from_date": ["<=", self.date],
				"to_date": [">=", self.date],
			},
			pluck="employee",
		)
		return {emp: True for emp in on_leave}

	def get_register_maps(self):
		"""Existing submitted register rows for this date, grouped by employee."""
		emp_ids = self.employee_ids()
		if not emp_ids:
			return {}, {}

		la_filters = {
			"employee": ["in", emp_ids],
			"attendance_date": self.date,
			"docstatus": 1,
		}
		ot_filters = {
			"employee": ["in", emp_ids],
			"overtime_date": self.date,
			"docstatus": 1,
		}

		la_map, ot_map = {}, {}

		for d in frappe.get_all(
			"Labour Attendance Register", filters=la_filters, fields=["name", "employee", "status"]
		):
			la_map.setdefault(d.employee, []).append(d)

		for d in frappe.get_all(
			"Overtime Attendance Register",
			filters=ot_filters,
			fields=["name", "employee", OT_HOURS_FIELD],
		):
			ot_map.setdefault(d.employee, []).append(d)

		return la_map, ot_map

	# ------------------------------------------------------------------
	# per-row checks
	# ------------------------------------------------------------------

	def validate_employee_active(self, emp, emp_name):
		if emp.status != "Active":
			frappe.throw(_("{0}: Employee is not Active.").format(emp_name))

	def validate_joining_date(self, emp, emp_name):
		if not emp.date_of_joining:
			frappe.throw(_("Joining Date not found for Employee {0}").format(emp_name))

		if getdate(self.date) < getdate(emp.date_of_joining):
			frappe.throw(
				_("{0}: Attendance date {1} is before the joining date {2}.").format(
					emp_name, self.date, emp.date_of_joining
				)
			)

	def validate_not_on_leave(self, employee, emp_name, leave_map):
		if leave_map.get(employee):
			frappe.throw(
				_(
					"Cannot mark attendance for {0} because an approved Leave Application exists for {1}."
				).format(emp_name, self.date)
			)

	def validate_overtime_hours(self, row, emp_name):
		hours = flt(row.overtime_hours)

		if hours < 0:
			frappe.throw(_("{0}: Overtime hours cannot be negative.").format(emp_name))

		if hours == 0:
			return

		if row.status not in OT_ALLOWED_STATUSES:
			frappe.throw(
				_("{0}: Cannot enter overtime hours when status is marked as {1}.").format(
					emp_name, row.status
				)
			)

	def register_clash(self, row, emp_name, existing_la, existing_ot):
		"""Why this row cannot be marked, given what the submitted registers already hold for the
		worker on this date (None when it can). The registers are written on submit, so drafts do
		not count: two drafts for one worker both save, and the second refuses at submit."""
		has_full = any(d.status == "Full Day" for d in existing_la)
		has_absent = any(d.status == "Absent" for d in existing_la)
		half_count = sum(1 for d in existing_la if d.status == "Half Day")

		# --- overtime: capped by daily total rather than blocked outright ---
		existing_ot_hours = sum(flt(d.get(OT_HOURS_FIELD)) for d in existing_ot)
		total_ot = existing_ot_hours + flt(row.overtime_hours)

		if total_ot > MAX_OT_HOURS_PER_DAY:
			return _(
				"{0}: Total overtime for {1} would be {2} hours ({3} already recorded), "
				"over the {4} hour daily limit."
			).format(
				emp_name,
				self.date,
				total_ot,
				existing_ot_hours,
				MAX_OT_HOURS_PER_DAY,
			)

		if row.status == "Overtime Only":
			if has_absent:
				return _("{0}: Cannot mark Overtime because Absent is already marked for {1}.").format(
					emp_name, self.date
				)
			return None

		if existing_ot and row.status not in OT_ALLOWED_STATUSES:
			return _("{0}: Cannot mark {1} because Overtime is already marked for {2}.").format(
				emp_name, row.status, self.date
			)

		mapped = STATUS_MAP.get(row.status)

		if has_full:
			return _("{0}: Already marked Full Day on {1}.").format(emp_name, self.date)

		if mapped == "Full Day" and half_count:
			return _("{0}: Cannot mark Present because a Half Day is already marked for {1}.").format(
				emp_name, self.date
			)

		if mapped == "Half Day" and half_count >= 2:
			return _("{0}: Only 2 Half Day attendances are allowed on {1}.").format(emp_name, self.date)

		if mapped == "Absent" and (half_count or has_full):
			return _("{0}: Cannot mark Absent because attendance is already marked for {1}.").format(
				emp_name, self.date
			)
		return None


# ----------------------------------------------------------------------
# register creation / cancellation
# ----------------------------------------------------------------------


def create_registers(doc_name):
	"""Create the Labour / Overtime register entries for a submitted Field Attendance.

	Safe to re-run: rows that already have a submitted register are skipped, so a
	retried background job will not double-post.
	"""
	doc = frappe.get_doc("Field Attendance", doc_name)

	existing_la = set(
		frappe.get_all(
			"Labour Attendance Register",
			filters={REGISTER_SOURCE_FIELD: doc_name, "docstatus": ["<", 2]},
			pluck="employee",
		)
	)
	existing_ot = set(
		frappe.get_all(
			"Overtime Attendance Register",
			filters={REGISTER_SOURCE_FIELD: doc_name, "docstatus": ["<", 2]},
			pluck="employee",
		)
	)

	# The sheet's own full day (frozen at submit); a sheet from before it existed gets the helper's.
	full_day_hours = doc.full_day_hours or get_full_day_hours(doc.project, doc.company)

	for row in doc.employee_list:
		mapped = STATUS_MAP.get(row.status)

		if mapped and row.employee not in existing_la:
			create_labour_attendance(
				employee=row.employee,
				date=doc.date,
				project=doc.project,
				status=mapped,
				reference=doc.name,
				comments=row.comments,
				wage_rate=row.labour_rate,
				task=doc.task,
				cost_code=row,
				full_day_hours=full_day_hours,
				day_type=doc.get("day_type") or "Regular",
			)

		if flt(row.overtime_hours) > 0 and row.employee not in existing_ot:
			create_overtime_attendance(
				employee=row.employee,
				date=doc.date,
				project=doc.project,
				overtime_hours=row.overtime_hours,
				reference=doc.name,
				comments=row.comments,
				overtime_rate=row.overtime_rate,
				task=doc.task,
				cost_code=row,
				full_day_hours=full_day_hours,
			)


def cancel_registers(doc_name):
	"""Cancel every submitted register entry created by this Field Attendance."""
	for doctype in ("Labour Attendance Register", "Overtime Attendance Register"):
		names = frappe.get_all(
			doctype,
			filters={REGISTER_SOURCE_FIELD: doc_name, "docstatus": 1},
			pluck="name",
		)

		for name in names:
			reg = frappe.get_doc(doctype, name)
			reg.flags.ignore_permissions = True
			reg.cancel()


def _cost_code_values(row):
	return {f: (row.get(f) if row else "") or "" for f in COST_CODE_FIELDS}


def create_labour_attendance(
	employee,
	date,
	project,
	status,
	reference,
	comments,
	wage_rate,
	task=None,
	cost_code=None,
	full_day_hours=None,
	day_type="Regular",
):
	doc = frappe.get_doc(
		{
			**_cost_code_values(cost_code),
			"doctype": "Labour Attendance Register",
			"day_type": "Off Day" if day_type in ("Off Day", "Holiday") else "Regular",
			"employee": employee,
			"attendance_date": date,
			"project": project,
			"status": status,
			"wage_rate": wage_rate,
			"task": task,
			"source": "Attendance",
			"full_day_hours": full_day_hours,
			"regular_hours": regular_hours_for(status, full_day_hours),
			REGISTER_SOURCE_FIELD: reference,
			"comments": comments,
		}
	)
	doc.insert(ignore_permissions=True)
	doc.submit()


def create_overtime_attendance(
	employee,
	date,
	project,
	overtime_hours,
	reference,
	comments,
	overtime_rate,
	task=None,
	cost_code=None,
	full_day_hours=None,
):
	doc = frappe.get_doc(
		{
			**_cost_code_values(cost_code),
			"doctype": "Overtime Attendance Register",
			"employee": employee,
			"overtime_date": date,
			"project": project,
			"overtime_rate": overtime_rate,
			OT_HOURS_FIELD: overtime_hours,
			"task": task,
			"source": "Attendance",
			"full_day_hours": full_day_hours,
			REGISTER_SOURCE_FIELD: reference,
			"comments": comments,
		}
	)
	doc.insert(ignore_permissions=True)
	doc.submit()


# ----------------------------------------------------------------------
# rates
# ----------------------------------------------------------------------


def get_employee_rates(emp, date, structure_cache=None, full_day_hours=None):
	"""`emp` is a dict from get_employee_map(), not an employee id. `full_day_hours` (the sheet's
	project / company full day, see utils.full_day) turns a salaried daily rate into the hourly
	overtime rate."""
	full_day_hours = full_day_hours or get_full_day_hours()
	if structure_cache is None:
		structure_cache = {}

	wage_rates = (flt(emp.custom_wage), flt(emp.custom_wage_for_overtime))

	if "buildsuite_hr" not in frappe.get_installed_apps():
		return wage_rates

	if emp.get("custom_labour_wage_type") != "Salaried":
		return wage_rates

	salary_structure = frappe.db.get_value(
		"Salary Structure Assignment",
		{"employee": emp.name, "from_date": ("<=", date), "docstatus": 1},
		"salary_structure",
		order_by="from_date desc",
	)

	if not salary_structure:
		frappe.throw(
			_("Salary Structure Assignment not found for {0} as on {1}.").format(
				emp.employee_name or emp.name, date
			)
		)

	if (salary_structure, full_day_hours) not in structure_cache:
		doc = frappe.get_doc("Salary Structure", salary_structure)
		net = sum(flt(e.amount) for e in doc.earnings) - sum(flt(d.amount) for d in doc.deductions)

		if net <= 0:
			frappe.throw(
				_(
					"Salary Structure {0} evaluates to a net of zero. "
					"Formula-based components need amounts before they can be used here."
				).format(salary_structure)
			)

		labour_rate = net / DAYS_PER_MONTH
		structure_cache[(salary_structure, full_day_hours)] = (labour_rate, labour_rate / full_day_hours)

	return structure_cache[(salary_structure, full_day_hours)]


# ----------------------------------------------------------------------
# whitelisted helpers
# ----------------------------------------------------------------------


def _labour_filters():
	"""Employment filter differs depending on whether hrms is on the site."""
	if "hrms" in frappe.get_installed_apps():
		return {"employment_type": "Labour"}
	return {"is_labour": 1}


@frappe.whitelist()
def get_employees(date: str, project: str | None = None):
	frappe.has_permission("Field Attendance", throw=True)

	leave_emps = []
	if "hrms" in frappe.get_installed_apps():
		leave_emps = frappe.get_all(
			"Leave Application",
			filters={
				"status": "Approved",
				"docstatus": 1,
				"from_date": ["<=", date],
				"to_date": [">=", date],
			},
			pluck="employee",
		)

	filters = {"status": "Active"}
	filters.update(_labour_filters())

	if leave_emps:
		filters["name"] = ["not in", leave_emps]

	return frappe.get_all(
		"Employee",
		filters=filters,
		fields=["name", "employee_name"],
		order_by="employee_name asc",
	)


@frappe.whitelist()
def get_assigned_employees(project: str):
	frappe.has_permission("Field Attendance", throw=True)

	if "hrms" in frappe.get_installed_apps():
		labour_condition = "e.employment_type = 'Labour'"
	else:
		labour_condition = "e.is_labour = 1"

	return frappe.db.sql_list(
		f"""
		SELECT pa.parent
		FROM `tabProject Assigned` pa
		JOIN `tabEmployee` e ON e.name = pa.parent
		WHERE pa.parenttype = 'Employee'
		  AND pa.project = %s
		  AND e.status = 'Active'
		  AND {labour_condition}
		""",
		(project,),
	)


@frappe.whitelist()
def get_last_day_attendance(project: str, current_date: str):
	frappe.has_permission("Field Attendance", throw=True)

	last_doc = frappe.db.get_value(
		"Field Attendance",
		{
			"project": project,
			"date": ["<", current_date],
			"docstatus": ["<", 2],
		},
		"name",
		order_by="date desc, creation desc",
	)

	if not last_doc:
		return []

	return frappe.get_all(
		"Field Attendance Employee",
		filters={"parent": last_doc, "parenttype": "Field Attendance"},
		fields=["employee", "employee_name"],
		parent="Field Attendance",
		order_by="idx asc",
	)

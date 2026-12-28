# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The Field app's Attendance and Subcontractors screens (api.field_attendance_app), as the
personas who use them:

- a site engineer gets the project's sheets a page at a time, newest created first, with their
  counts by status, searched (sheet id or worker) and filtered by status on the server; the roster,
  the crews that have members (every member) and the last sheet before the chosen date; a quantity
  surveyor (no Field Attendance) is refused;
- a sheet can be marked for another day; a worker already marked enough for the day on a
  submitted sheet is refused by the doctype itself, every such worker named; saving makes a draft
  and the record action bar (field_records.run_record_action) submits it;
- the worker search is paged and searched on the server, the project's roster first;
- the subcontractors of the day are the ones the project home's tile counts, with today's
  submitted headcount, paged, with "X of Y recorded" over all of them; someone who may only read
  headcounts is refused; each subcontractor carries today's entries (drafts too) and the shifts
  still free for another; the project's entries are listed and opened by those who may read them,
  and a draft is submitted from its view."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api.field import get_project
from buildsuite_core.api.field_attendance import save_field_attendance, submit_field_attendance
from buildsuite_core.api.field_attendance_app import (
	get_attendance_context,
	get_subcontractor_day,
	list_attendance_sheets,
	list_manpower_entries,
	search_workers,
)
from buildsuite_core.api.field_employee import ensure_labour_employment_type
from buildsuite_core.api.field_records import get_record_actions, run_record_action
from buildsuite_core.api.subcontractor_manpower import get_entry, save_entry
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils.subcon_manpower import ENTRY


class _FieldBase(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.today = nowdate()
		self.project = self._make_project(company=self.company).name

	def _engineer(self):
		user = self._make_user("Site Engineer")
		doc = frappe.get_doc("Project", self.project)
		doc.append("custom_team_members", {"user": user})
		doc.save(ignore_permissions=True)
		return user

	def _worker(self, name, projects=()):
		return (
			frappe.get_doc(
				{
					"doctype": "Employee",
					"naming_series": "HR-EMP-",
					"first_name": f"{name} {frappe.generate_hash(length=4)}",
					"gender": "Male",
					"date_of_birth": "1990-01-01",
					"date_of_joining": "2020-01-01",
					"status": "Active",
					"company": self.company,
					"is_labour": 1,
					"employment_type": ensure_labour_employment_type(),
					"custom_wage": 900,
					"custom_wage_for_overtime": 50,
					"custom_project_assigned": [{"project": p} for p in projects],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)


class TestFieldAttendanceApp(_FieldBase):
	def _sheet(self, date, rows, submit=False):
		res = save_field_attendance(
			project=self.project,
			date=date,
			status="Present",
			employee_list=frappe.as_json(rows),
		)
		if submit:
			submit_field_attendance(res["name"])
		return res["name"]

	def test_a_site_engineer_gets_the_sheets_roster_and_last_day(self):
		on_roster = self._worker("Rostered", [self.project])
		other = self._worker("Other")
		yesterday = self._sheet(
			add_days(self.today, -1),
			[
				{"employee": on_roster, "status": "Present", "overtime_hours": 2},
				{"employee": other, "status": "Absent"},
			],
		)
		frappe.set_user(self._engineer())
		ctx = get_attendance_context(self.project)

		self.assertEqual(ctx["today"], self.today)
		sheet = next(s for s in list_attendance_sheets(self.project)["rows"] if s["name"] == yesterday)
		self.assertEqual((sheet["present"], sheet["absent"], sheet["overtime_hours"]), (1, 1, 2))
		self.assertEqual(sheet["half_day"], 0)
		self.assertEqual([w["employee"] for w in ctx["roster"]], [on_roster])
		self.assertEqual(ctx["last_sheet"]["name"], yesterday)
		self.assertEqual({w["employee"] for w in ctx["last_sheet"]["employees"]}, {on_roster, other})

	def test_the_sheets_come_a_page_at_a_time(self):
		worker = self._worker("Paged", [self.project])
		names = [
			self._sheet(add_days(self.today, -d), [{"employee": worker, "status": "Present"}])
			for d in (1, 2, 3)
		]
		frappe.set_user(self._engineer())
		first = list_attendance_sheets(self.project, start=0, page_length=2)
		second = list_attendance_sheets(self.project, start=2, page_length=2)
		newest_first = names[::-1]  # by creation, whatever the sheet's date
		self.assertEqual([r["name"] for r in first["rows"]], newest_first[:2])
		self.assertEqual([r["name"] for r in second["rows"]], newest_first[2:])
		self.assertTrue(first["has_more"])
		self.assertFalse(second["has_more"])
		self.assertEqual(first["total"], 3)

	def test_todays_sheet_is_not_the_last_day(self):
		worker = self._worker("Today", [self.project])
		self._sheet(self.today, [{"employee": worker, "status": "Present"}])
		frappe.set_user(self._engineer())
		self.assertIsNone(get_attendance_context(self.project)["last_sheet"])

	def test_the_search_puts_the_roster_first_and_pages(self):
		tag = frappe.generate_hash(length=5)
		elsewhere = self._worker(f"Aaa {tag}")
		on_roster = self._worker(f"Zzz {tag}", [self.project])
		frappe.set_user(self._engineer())
		first = search_workers(self.project, search=tag, start=0, page_length=1)
		second = search_workers(self.project, search=tag, start=1, page_length=1)
		self.assertEqual([w["employee"] for w in first["rows"]], [on_roster])
		self.assertTrue(first["rows"][0]["on_roster"])
		self.assertEqual([w["employee"] for w in second["rows"]], [elsewhere])
		self.assertFalse(second["rows"][0]["on_roster"])
		self.assertEqual((first["total"], first["has_more"], second["has_more"]), (2, True, False))

	def test_the_search_finds_a_worker_beyond_the_first_page(self):
		tag = frappe.generate_hash(length=5)
		self._worker(f"Aaa {tag}")
		wanted = self._worker(f"Zzz {tag} Needle")
		frappe.set_user(self._engineer())
		self.assertTrue(search_workers(self.project, search=tag, page_length=1)["has_more"])
		found = search_workers(self.project, search=f"{tag} Needle", page_length=1)
		self.assertEqual([w["employee"] for w in found["rows"]], [wanted])

	def test_workers_on_the_sheet_are_left_out(self):
		tag = frappe.generate_hash(length=5)
		kept = self._worker(f"Aaa {tag}", [self.project])
		dropped = self._worker(f"Bbb {tag}", [self.project])
		frappe.set_user(self._engineer())
		found = search_workers(self.project, search=tag, exclude=frappe.as_json([dropped]))
		self.assertEqual([w["employee"] for w in found["rows"]], [kept])
		self.assertEqual(found["total"], 1)

	def test_the_list_is_newest_created_first_and_searched_and_filtered_on_the_server(self):
		a = self._worker("Listed A", [self.project])
		tag = frappe.generate_hash(length=6)
		b = self._worker(f"Needle {tag}", [self.project])
		older = self._sheet(self.today, [{"employee": a, "status": "Present"}], submit=True)
		newer = self._sheet(add_days(self.today, -5), [{"employee": b, "status": "Half Day"}])
		frappe.set_user(self._engineer())

		rows = list_attendance_sheets(self.project)["rows"]
		self.assertEqual([r["name"] for r in rows][:2], [newer, older])
		self.assertEqual((rows[0]["present"], rows[0]["half_day"]), (0, 1))  # a half day is its own

		found = list_attendance_sheets(self.project, search=tag)
		self.assertEqual(([r["name"] for r in found["rows"]], found["total"]), ([newer], 1))
		self.assertEqual(
			[r["name"] for r in list_attendance_sheets(self.project, search=older)["rows"]], [older]
		)
		self.assertEqual(
			[r["name"] for r in list_attendance_sheets(self.project, status="submitted")["rows"]], [older]
		)
		self.assertEqual(
			[r["name"] for r in list_attendance_sheets(self.project, status="draft")["rows"]], [newer]
		)
		self.assertEqual(list_attendance_sheets(self.project, status="cancelled")["total"], 0)

	def test_a_sheet_can_be_marked_for_another_day(self):
		worker = self._worker("Back dated", [self.project])
		earlier = self._sheet(add_days(self.today, -10), [{"employee": worker, "status": "Present"}])
		frappe.set_user(self._engineer())
		day = add_days(self.today, -3)
		name = self._sheet(day, [{"employee": worker, "status": "Present"}])
		self.assertEqual(str(frappe.db.get_value("Field Attendance", name, "date")), day)
		# "Same as last day" is the last sheet before the chosen date, not before today.
		ctx = get_attendance_context(self.project, date=day)
		self.assertEqual((ctx["date"], ctx["last_sheet"]["name"]), (day, earlier))
		self.assertIsNone(get_attendance_context(self.project, date=add_days(self.today, -10))["last_sheet"])

	def test_a_worker_already_marked_for_the_day_is_refused_by_name(self):
		first = self._worker("Twice A", [self.project])
		second = self._worker("Twice B", [self.project])
		fresh = self._worker("Fresh", [self.project])
		frappe.set_user(self._engineer())
		self._sheet(
			self.today,
			[{"employee": first, "status": "Present"}, {"employee": second, "status": "Present"}],
			submit=True,
		)
		with self.assertRaises(frappe.ValidationError) as caught:
			self._sheet(
				self.today,
				[
					{"employee": first, "status": "Present"},
					{"employee": second, "status": "Half Day"},
					{"employee": fresh, "status": "Present"},
				],
			)
		message = str(caught.exception)
		for emp in (first, second):
			self.assertIn(f"{frappe.db.get_value('Employee', emp, 'employee_name')}:", message)
		self.assertNotIn(frappe.db.get_value("Employee", fresh, "employee_name"), message)
		# Overtime on top of a full day is still allowed, as on the desktop.
		self._sheet(self.today, [{"employee": first, "status": "Overtime Only", "overtime_hours": 2}])
		# Another day is free.
		self._sheet(add_days(self.today, -1), [{"employee": first, "status": "Present"}])

	def test_saving_makes_a_draft_that_the_action_bar_submits(self):
		worker = self._worker("Draft first", [self.project])
		frappe.set_user(self._engineer())
		name = self._sheet(self.today, [{"employee": worker, "status": "Present", "overtime_hours": 1}])
		self.assertEqual(frappe.db.get_value("Field Attendance", name, "docstatus"), 0)
		self.assertFalse(frappe.db.exists("Labour Attendance Register", {"field_attendance": name}))
		actions = get_record_actions("Field Attendance", name)
		self.assertTrue(actions["can_edit"] and actions["can_submit"] and actions["can_delete"])

		after = run_record_action("Field Attendance", name, "submit")
		self.assertEqual(after["docstatus"], 1)
		self.assertFalse(after["can_edit"])
		self.assertTrue(
			frappe.db.exists("Labour Attendance Register", {"field_attendance": name, "docstatus": 1})
		)
		# A submitted sheet is never edited.
		with self.assertRaises(frappe.ValidationError):
			save_field_attendance(
				name=name,
				project=self.project,
				date=self.today,
				employee_list=frappe.as_json([{"employee": worker, "status": "Absent"}]),
			)

	def test_load_a_crew_gives_every_member_and_hides_empty_crews(self):
		members = [self._worker(f"Crew {i}") for i in range(4)]
		crew = frappe.get_doc(
			{
				"doctype": "Crew",
				"crew_name": f"Full crew {frappe.generate_hash(length=4)}",
				"company": self.company,
				"members": [{"field_employee": m} for m in members],
			}
		).insert(ignore_permissions=True)
		empty = frappe.get_doc(
			{
				"doctype": "Crew",
				"crew_name": f"Empty crew {frappe.generate_hash(length=4)}",
				"company": self.company,
			}
		).insert(ignore_permissions=True)
		frappe.set_user(self._engineer())
		crews = {c["name"]: c for c in get_attendance_context(self.project)["crews"]}
		self.assertEqual([m["employee"] for m in crews[crew.name]["members"]], members)
		self.assertNotIn(empty.name, crews)
		self.assertTrue(all(c["members"] for c in crews.values()))

	def test_a_quantity_surveyor_is_refused(self):
		frappe.set_user(self._make_user("Quantity Surveyor"))
		with self.assertRaises(frappe.PermissionError):
			get_attendance_context(self.project)
		with self.assertRaises(frappe.PermissionError):
			list_attendance_sheets(self.project)
		with self.assertRaises(frappe.PermissionError):
			search_workers(self.project)


class TestFieldSubcontractorDay(_FieldBase):
	def _sub(self):
		return frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Field Sub {frappe.generate_hash(length=6)}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
			}
		).insert(ignore_permissions=True)

	def _work_order(self, sub):
		wo = frappe.get_doc(
			{
				"doctype": "Subcontractor Work Order",
				"subcontractor": sub.name,
				"project": self.project,
				"company": self.company,
				"date": add_days(self.today, -30),
				"billing_basis": "Man-day",
				"retention_percent": 5,
				"lines": [{"scope": "Masons", "trade": "Mason", "uom": "Nos", "qty": 100, "rate": 1000}],
			}
		).insert(ignore_permissions=True)
		wo.submit()
		return wo.reload()

	def test_the_day_agrees_with_the_project_tile(self):
		done_sub, open_sub = self._sub(), self._sub()
		done_wo = self._work_order(done_sub)
		self._work_order(open_sub)
		entry = frappe.get_doc(
			{
				"doctype": ENTRY,
				"work_order": done_wo.name,
				"date": self.today,
				"shift": "Day",
				"rows": [
					{
						"trade": "Mason",
						"headcount": 6,
						"billable": 1,
						"work_order_line": done_wo.lines[0].name,
					}
				],
			}
		).insert(ignore_permissions=True)
		entry.submit()

		frappe.set_user(self._engineer())
		day = get_subcontractor_day(self.project)
		by_sub = {s["subcontractor"]: s for s in day["rows"]}
		self.assertEqual(set(by_sub), {done_sub.name, open_sub.name})
		self.assertTrue(by_sub[done_sub.name]["done"])
		self.assertEqual(by_sub[done_sub.name]["headcount"], 6)
		self.assertFalse(by_sub[open_sub.name]["done"])
		self.assertEqual(len(by_sub[open_sub.name]["work_orders"][0]["lines"]), 1)

		tile = get_project(self.project)["tiles"]["subcontractors"]
		self.assertEqual((tile["total"], tile["left"]), (day["count"], day["count"] - day["recorded"]))

	def test_readers_see_the_day_read_only(self):
		"""The office reads headcounts without recording them (director, accountant, procurement):
		the project home shows them the Subcontractors tile and the day, marked can_record false; the
		site engineer records."""
		self._work_order(self._sub())
		for persona in ("Director / Owner", "Accountant", "Procurement Officer"):
			with self.subTest(persona=persona):
				frappe.set_user("Administrator")
				frappe.set_user(self._make_user(persona))
				self.assertFalse(frappe.has_permission(ENTRY, "create"))
				tile = get_project(self.project)["tiles"]["subcontractors"]
				self.assertEqual((tile["total"], tile["left"], tile["can_record"]), (1, 1, False))
				day = get_subcontractor_day(self.project)
				self.assertEqual((day["count"], day["can_record"]), (1, False))
		frappe.set_user("Administrator")
		frappe.set_user(self._engineer())
		self.assertTrue(get_subcontractor_day(self.project)["can_record"])
		self.assertTrue(get_project(self.project)["tiles"]["subcontractors"]["can_record"])

	def test_the_day_is_paged_but_counts_all(self):
		subs = [self._sub() for _ in range(3)]
		for sub in subs:
			self._work_order(sub)
		frappe.set_user(self._engineer())
		first = get_subcontractor_day(self.project, start=0, page_length=2)
		second = get_subcontractor_day(self.project, start=2, page_length=2)
		got = [r["subcontractor"] for r in first["rows"] + second["rows"]]
		self.assertEqual(sorted(got), sorted(s.name for s in subs))
		self.assertEqual(len(set(got)), 3)
		self.assertEqual((first["has_more"], second["has_more"], first["total"]), (True, False, 3))
		self.assertEqual((second["count"], second["recorded"]), (3, 0))  # the header counts all

		one = get_subcontractor_day(self.project, subcontractor=subs[2].name, page_length=1)
		self.assertEqual([r["subcontractor"] for r in one["rows"]], [subs[2].name])
		self.assertEqual(one["count"], 3)

	def test_someone_who_may_not_read_headcounts_is_refused(self):
		# A reader sees the day read-only (test_readers_see_the_day_read_only); HR does not read it.
		frappe.set_user(self._make_user("HR Manager"))
		self.assertFalse(frappe.has_permission(ENTRY, "read"))
		with self.assertRaises(frappe.PermissionError):
			get_subcontractor_day(self.project)

	def _entry(self, wo, shift="Day", submit=False):
		res = save_entry(
			frappe.as_json(
				{
					"project": self.project,
					"subcontractor": wo.subcontractor,
					"work_order": wo.name,
					"date": self.today,
					"shift": shift,
					"rows": [
						{
							"trade": "Mason",
							"headcount": 4,
							"billable": 1,
							"work_order_line": wo.lines[0].name,
						}
					],
				}
			)
		)
		if submit:
			run_record_action(ENTRY, res["name"], "submit")
		return res["name"]

	def test_todays_entries_and_free_shifts_come_with_each_subcontractor(self):
		sub = self._sub()
		wo = self._work_order(sub)
		from buildsuite_core.utils.subcon_manpower import shift_names

		all_shifts = shift_names()  # the site's Shift Type records
		frappe.set_user(self._engineer())
		row = get_subcontractor_day(self.project)["rows"][0]
		self.assertEqual((row["entries"], row["free_shifts"]), ([], all_shifts))

		draft = self._entry(wo)
		row = get_subcontractor_day(self.project)["rows"][0]
		self.assertEqual([e["name"] for e in row["entries"]], [draft])
		self.assertEqual((row["entries"][0]["docstatus"], row["done"]), (0, False))
		self.assertEqual(row["free_shifts"], [s for s in all_shifts if s != "Day"])  # Day has an entry

		run_record_action(ENTRY, draft, "submit")
		night = self._entry(wo, shift="Night", submit=True)
		day = get_subcontractor_day(self.project)
		row = day["rows"][0]
		self.assertEqual({e["name"] for e in row["entries"]}, {draft, night})
		self.assertEqual(
			(row["done"], row["headcount"], row["free_shifts"], day["recorded"]),
			(True, 8, [s for s in all_shifts if s not in ("Day", "Night")], 1),
		)

	def test_recording_makes_a_draft_that_the_action_bar_submits(self):
		sub = self._sub()
		wo = self._work_order(sub)
		foreman = self._make_user("Foreman / Supervisor")
		frappe.set_user(foreman)
		name = self._entry(wo)
		self.assertEqual(frappe.db.get_value(ENTRY, name, "docstatus"), 0)
		detail = get_entry(name)
		self.assertEqual((detail["filed_by"], detail["total_headcount"]), (foreman, 4))
		self.assertTrue(detail["created_on"])
		self.assertTrue(detail["rows"][0]["line_label"])
		self.assertTrue(get_record_actions(ENTRY, name)["can_submit"])
		self.assertEqual(run_record_action(ENTRY, name, "submit")["docstatus"], 1)
		# The entry's own rule: one submitted entry per day and shift.
		again = self._entry(wo)
		with self.assertRaises(frappe.ValidationError):
			run_record_action(ENTRY, again, "submit")

	def test_the_projects_entries_are_listed_filtered_and_opened_by_who_may_read_them(self):
		one, two = self._sub(), self._sub()
		wo_one, wo_two = self._work_order(one), self._work_order(two)
		frappe.set_user(self._engineer())
		submitted = self._entry(wo_one, submit=True)
		draft = self._entry(wo_two)

		page = list_manpower_entries(self.project)
		self.assertEqual({r["name"] for r in page["rows"]}, {submitted, draft})
		self.assertEqual({s["value"] for s in page["subcontractors"]}, {one.name, two.name})
		self.assertEqual(
			[r["name"] for r in list_manpower_entries(self.project, subcontractor=two.name)["rows"]], [draft]
		)
		self.assertEqual(
			[r["name"] for r in list_manpower_entries(self.project, status="submitted")["rows"]], [submitted]
		)
		self.assertEqual(
			[r["name"] for r in list_manpower_entries(self.project, search=one.supplier_name)["rows"]],
			[submitted],
		)
		self.assertEqual(list_manpower_entries(self.project, date=add_days(self.today, -1))["total"], 0)
		self.assertEqual(get_entry(draft)["name"], draft)

		frappe.set_user(self._make_user("Accountant"))  # reads headcounts
		self.assertEqual(list_manpower_entries(self.project)["total"], 2)
		self.assertFalse(get_record_actions(ENTRY, draft)["can_submit"])

		frappe.set_user(self._make_user("HR Manager"))  # no manpower entries at all
		with self.assertRaises(frappe.PermissionError):
			list_manpower_entries(self.project)
		with self.assertRaises(frappe.PermissionError):
			get_entry(submitted)

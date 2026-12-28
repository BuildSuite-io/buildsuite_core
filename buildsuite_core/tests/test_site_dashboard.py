# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The project dashboard (prototype S535, S536): the diary's rules on plain rows, then the endpoints
on real records, as the people who may and may not open it."""

import datetime

import frappe
from frappe.utils import add_days, getdate, nowdate

from buildsuite_core.api import site_dashboard as sd
from buildsuite_core.tests.test_project_scope import _ScopeBase
from buildsuite_core.utils import site_diary

TODAY = datetime.date(2026, 6, 30)


def _d(day):
	return datetime.date(2026, 6, day)


def _task(name, progress=0, end=None, status="In Progress"):
	return frappe._dict(
		name=name, subject=f"Task {name}", project="P", task_status=status, progress=progress, end_date=end
	)


def _entry(task, day, pct, **values):
	return frappe._dict(
		{
			"name": f"{task}-{day}-{pct}",
			"task": task,
			"entry_date": _d(day),
			"creation": f"2026-06-{day:02d} 10:00:00",
			"cumulative_progress": pct,
			**values,
		}
	)


def _labour(worker, day, regular=8, ot=0):
	return {
		"employee": worker,
		"date": _d(day),
		"regular_hours": regular,
		"man_days": regular / 8,
		"ot_hours": ot,
	}


def _heads(trade, day, count, ot=0):
	return frappe._dict(trade=trade, date=_d(day), headcount=count, overtime_hours=ot)


class TestSiteDiaryRules(_ScopeBase):
	def setUp(self):
		pass  # plain rows only: no records, no users

	def tearDown(self):
		pass

	def _diary(self, tasks, entries, **rows):
		by_task = site_diary.entries_by_task(tasks, entries)
		diary = site_diary.build_diary(tasks=tasks, by_task=by_task, as_of=TODAY, **rows)
		return {d.date: d for d in diary}

	def test_history_is_the_mean_of_the_tasks_last_updates(self):
		tasks = [_task("A", 80), _task("B", 100, end=_d(12), status="Completed")]
		by_task = site_diary.entries_by_task(tasks, [_entry("A", 10, 40), _entry("A", 20, 80)])
		history = site_diary.progress_history(tasks, by_task, _d(1), TODAY)
		self.assertEqual(
			[(h["date"].day, h["pct"]) for h in history],
			# B was marked complete with no update: it counts from its planned finish.
			[(1, 0), (10, 20), (12, 70), (20, 90), (30, 90)],
		)

	def test_attention_lists_blocked_late_and_quiet_work_only(self):
		tasks = [
			_task("late", 20, end=_d(10)),
			_task("blocked", 50, end=_d(29)),
			_task("quiet", 30, end=datetime.date(2026, 8, 1)),
			_task("fine", 30, end=datetime.date(2026, 8, 1)),
			_task("done", 100, end=_d(5), status="Completed"),
		]
		entries = [
			_entry("late", 28, 20),
			_entry("blocked", 28, 50, blocker=1, blocker_detail="No slabs"),
			_entry("quiet", 16, 30),
			_entry("fine", 17, 30),
		]
		found = site_diary.attention_list(tasks, site_diary.entries_by_task(tasks, entries), TODAY)
		self.assertEqual([a["task"] for a in found], ["blocked", "late", "quiet"])
		self.assertEqual(
			(found[0]["note"], found[1]["days_late"], found[2]["quiet_days"]), ("No slabs", 20, 14)
		)

	def test_a_day_shows_what_moved_and_what_was_due(self):
		days = self._diary(
			[_task("A", 100, end=_d(10)), _task("B", 0, end=_d(12))],
			[_entry("A", 9, 60), _entry("A", 15, 100)],
		)
		self.assertEqual((days[_d(15)].moves[0]["from"], days[_d(15)].moves[0]["to"]), (60, 100))
		self.assertEqual(days[_d(15)].finished[0]["days_late"], 5)
		self.assertEqual(days[_d(10)].due[0]["pct"], 60)
		self.assertFalse(days[_d(10)].recorded)  # a plan date, not a site record
		self.assertEqual(days[_d(12)].due[0]["pct"], 0)
		self.assertEqual(days[_d(15)].gap_before, 5)

	def test_people_are_counted_once(self):
		days = self._diary(
			[_task("A")],
			# 9 people typed on the update: ignored, attendance was filed that day.
			[_entry("A", 10, 10, skilled=4, unskilled=5), _entry("A", 11, 20, skilled=2, unskilled=1)],
			labour_rows=[_labour("E1", 10), _labour("E1", 10, regular=0, ot=2), _labour("E2", 10)],
			manpower=[_heads("Mason", 10, 5, ot=3), _heads("Helper", 10, 2)],
			trade_of={"E1": "Mason"},
		)
		labour = days[_d(10)].labour
		self.assertEqual((labour["own"], labour["subcontract"], labour["reported"]), (2, 7, 0))
		self.assertEqual((labour["total"], labour["ot_hours"]), (9, 5))
		self.assertEqual({t["trade"]: t["count"] for t in labour["trades"]}, {"Mason": 6, "Helper": 2, "": 1})
		# Nothing filed on the 11th: the count typed on the update stands in, and says so.
		self.assertEqual((days[_d(11)].labour["total"], days[_d(11)].labour["reported"]), (3, 3))

	def test_a_stage_that_missed_its_finish_is_a_delay(self):
		stage = frappe._dict(
			name="S", stage_name="Structure", planned_start=_d(2), planned_end=_d(20), tasks=["A"]
		)
		days = self._diary([_task("A", 70)], [_entry("A", 18, 70)], stages=[stage])
		self.assertEqual(days[_d(20)].stages[0]["pct"], 70)
		self.assertTrue(site_diary.day_has(days[_d(20)], "delays"))
		self.assertFalse(site_diary.day_has(days[_d(2)], "delays"))

	def test_nothing_after_today_is_on_the_diary(self):
		tasks = [_task("A", end=datetime.date(2026, 7, 5))]
		by_task = site_diary.entries_by_task(tasks, [])
		self.assertEqual(site_diary.build_diary(tasks=tasks, by_task=by_task, as_of=TODAY), [])


class TestSiteDashboard(_ScopeBase):
	def setUp(self):
		super().setUp()
		self.today = getdate(nowdate())
		frappe.db.set_value(
			"Project",
			self.mine,
			{
				"expected_start_date": add_days(self.today, -50),
				"expected_end_date": add_days(self.today, 50),
			},
		)
		self.task = self._make_task(self.mine, "In Progress")
		self.entry = self._file_tpe(self.task.name, 30)

	def _order(self, project):
		po = self._po(self._supplier().name, project)
		po.submit()
		return po

	def _receive(self, po):
		from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

		pr = make_purchase_receipt(po.name)
		pr.project = po.project
		pr.insert(ignore_permissions=True)
		pr.submit()
		return pr

	def test_the_overview_agrees_with_the_project(self):
		data = sd.get_site_dashboard(self.mine)
		self.assertEqual(data["position"]["actual"], 30)
		self.assertEqual(data["position"]["expected"], 50)
		self.assertEqual(data["position"]["slip_days"], 20)
		self.assertEqual(data["history"][-1]["pct"], 30)
		self.assertEqual(data["last_week"]["updates"], 1)

	def test_a_day_carries_each_record_once(self):
		po = self._order(self.mine)
		pr = self._receive(po)
		self._order(self.theirs)
		days = sd.get_site_diary(self.mine)["days"]
		day = next(d for d in days if d.date == self.today)
		self.assertEqual([m["entry"] for m in day.moves], [self.entry.name])
		self.assertEqual([o.name for o in day.orders], [po.name])
		self.assertEqual([r.name for r in day.deliveries], [pr.name])
		self.assertEqual(day.deliveries[0]["items"][0]["amount"], 100)

	def test_a_draft_order_is_not_on_the_diary(self):
		self._po(self._supplier().name, self.mine)
		self.assertEqual(sd.get_site_diary(self.mine, kind="purchases")["total"], 0)

	def test_the_filter_and_the_pages(self):
		self.assertEqual(sd.get_site_diary(self.mine, kind="progress")["total"], 1)
		self.assertEqual(sd.get_site_diary(self.mine, kind="labour")["total"], 0)
		self.assertEqual(sd.get_site_diary(self.mine, start=1)["days"], [])

	def test_the_calendar_gives_one_month(self):
		data = sd.get_site_calendar(self.mine)
		self.assertEqual(data["month"], str(self.today)[:7])
		self.assertIn(self.today, [d.date for d in data["days"]])
		self.assertEqual(sd.get_site_calendar(self.mine, month="2001-01")["days"], [])
		self.assertRaises(frappe.ValidationError, sd.get_site_calendar, self.mine, month="soon")

	def test_photos_come_from_the_progress_updates(self):
		png = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"site-{self._n}.png",
				"file_url": f"/files/site-{self._n}.png",
				"attached_to_doctype": "Task Progress Entry",
				"attached_to_name": self.entry.name,
			}
		)
		png.flags.ignore_validate = True
		png.db_insert()
		photos = sd.get_site_photos(self.mine)
		self.assertEqual((photos["total"], photos["photos"][0]["task"]), (1, self.task.name))
		self.assertEqual(sd.get_site_dashboard(self.mine)["photos"][0]["progress"], 30)

	def test_a_part_must_belong_to_the_project(self):
		self.assertRaises(frappe.ValidationError, sd.get_site_dashboard, self.mine, part=self.theirs)
		child = self._project()
		frappe.db.set_value("Project", child, "parent_project", self.mine)
		data = sd.get_site_dashboard(self.mine, part=child)
		self.assertEqual((data["part"], data["task_count"]), (child, 0))
		self.assertEqual(data["project"]["name"], self.mine)

	def test_who_may_open_it(self):
		for persona in ("Director / Owner", "Project Manager", "BuildSuite Administrator"):
			with self.subTest(persona=persona):
				frappe.set_user(self._user(persona, self.mine))
				self.assertEqual(sd.get_site_dashboard(self.mine)["position"]["actual"], 30)
				frappe.set_user("Administrator")
		for persona in ("Accountant", "Site Engineer", "Foreman / Supervisor", "Store Keeper"):
			with self.subTest(persona=persona):
				frappe.set_user(self._user(persona, self.mine))
				for read in (
					sd.get_site_dashboard,
					sd.get_site_diary,
					sd.get_site_calendar,
					sd.get_site_photos,
				):
					self.assertRaises(frappe.PermissionError, read, self.mine)
				frappe.set_user("Administrator")

	def test_a_pm_on_a_team_opens_their_own_project_only(self):
		frappe.set_user(self._user("Project Manager", self.mine))
		sd.get_site_dashboard(self.mine)
		self.assertRaises(frappe.PermissionError, sd.get_site_dashboard, self.theirs)

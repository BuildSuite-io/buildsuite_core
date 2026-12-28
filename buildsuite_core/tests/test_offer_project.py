# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A project from a won quotation, an awarded tender or an approved estimate (prototype S507, S532):
one project per job, payment terms asked for and added later without counting the price twice, the
groups ticked, the quantities in the tasks, and a bid the client has not answered yet."""

import frappe
from frappe.utils import add_days, today

from buildsuite_core.api import boq as boq_api
from buildsuite_core.api import offer_project as api
from buildsuite_core.api import project_billing as billing_api
from buildsuite_core.api import quotation as quotation_api
from buildsuite_core.api import tender as tender_api
from buildsuite_core.tests.test_permission_matrix import _PersonaBase

TENDER = "BuildSuite Tenders"


class TestOfferProject(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.customer = self._make_customer().name
		self.boq = self._estimate()

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	# --- builders ------------------------------------------------------------------------------
	def _estimate(self):
		boq = frappe.get_doc(
			{
				"doctype": "BOQ",
				"company": self.company,
				"customer": self.customer,
				"title": f"Villa {frappe.generate_hash(length=6)}",
				"margin_rate": 10,
			}
		).insert(ignore_permissions=True)
		for code, name, lines in (
			("A", "Structure", [("Concrete", "Kg", 120, 100), ("Site set-up", "Lump Sum", 1, 5000)]),
			("B", "Finishes", [("Painting", "Nos", 40, 50)]),
		):
			group = frappe.get_doc(
				{"doctype": "BOQ Group", "boq": boq.name, "code": code, "group_name": name}
			).insert(ignore_permissions=True)
			for i, (text, unit, qty, rate) in enumerate(lines, 1):
				boq_api._lump_sum_uom()
				frappe.get_doc(
					{
						"doctype": "BOQ Item",
						"boq": boq.name,
						"boq_group": group.name,
						"code": f"{code}{i}",
						"description": text,
						"unit": unit,
						"planned_qty": qty,
						"rate": rate,
					}
				).insert(ignore_permissions=True)
		boq_api.approve_boq(boq.name)
		return boq.name  # planned 12000 + 5000 + 2000 = 19000

	def _terms(self, doctype, name):
		for row in (
			{"payment_milestone": "Advance", "payable": "On signing", "percentage": 20},
			{
				"payment_milestone": "Handover",
				"payable": "On a date",
				"percentage": 80,
				"days_after_project_start": 90,
			},
		):
			doc = frappe.get_doc(doctype, name)
			doc.append("payment_milestones", row)
			doc.save(ignore_permissions=True)

	def _quotation(self, won=True, terms=True):
		name = boq_api.create_bid_from_boq(self.boq, "Quotation")["name"]
		if terms:
			self._terms("Quotation", name)
		quotation_api.send_quotation(name)
		if won:
			quotation_api.accept_quotation(name)
		return name

	def _tender(self):
		name = boq_api.create_bid_from_boq(self.boq, "Tender", submission_deadline=add_days(today(), 30))[
			"name"
		]
		self._terms(TENDER, name)
		tender_api.set_tender_status(name, "Submitted")
		tender_api.set_tender_status(name, "Under Evaluation")
		tender_api.set_tender_status(name, "Awarded")
		return name

	def _create(self, doctype, name, **values):
		return api.create_project_from_offer(
			doctype, name, project_name=f"Job {frappe.generate_hash(length=6)}", **values
		)

	def _groups(self):
		return {
			g.code: g.name
			for g in frappe.get_all("BOQ Group", filters={"boq": self.boq}, fields=["code", "name"])
		}

	# --- from the quotation and the tender -----------------------------------------------------
	def test_a_won_quotation_makes_the_project_with_its_estimate(self):
		q = self._quotation()
		plan = api.offer_project_plan("Quotation", q)
		self.assertEqual((plan["mode"], plan["estimate"]["name"]), ("create", self.boq))
		self.assertEqual(
			[m["amount"] for m in plan["milestones"]], [plan["price"] * 0.2, plan["price"] * 0.8]
		)
		res = self._create("Quotation", q)
		project = frappe.get_doc("Project", res["project"])
		self.assertEqual(res["work"], {"work_packages": 2, "tasks": 3})
		self.assertEqual((project.contract_value, project.estimated_costing), (plan["price"], 19000))
		self.assertEqual((project.customer, project.custom_contract_document), (self.customer, q))
		self.assertEqual(len(project.payment_milestones), 2)
		self.assertEqual(frappe.db.get_value("BOQ", self.boq, "project"), project.name)
		self.assertEqual(api.offer_project_plan("Quotation", q)["project"], project.name)

	def test_an_awarded_tender_makes_the_project_the_same_way(self):
		t = self._tender()
		res = self._create(TENDER, t, work="packages")
		project = frappe.get_doc("Project", res["project"])
		self.assertEqual(res["work"], {"work_packages": 2, "tasks": 0})
		self.assertEqual(project.contract_value, frappe.db.get_value(TENDER, t, "bid_before_tax"))
		self.assertEqual(len(project.payment_milestones), 2)
		self.assertEqual(frappe.db.get_value(TENDER, t, "project"), project.name)

	def test_an_offer_not_won_makes_no_project(self):
		q = self._quotation(won=False)
		self.assertEqual(api.offer_project_plan("Quotation", q)["mode"], "blocked")
		self.assertRaises(frappe.ValidationError, self._create, "Quotation", q)

	def test_the_estimate_can_be_left_out_and_added_later(self):
		q = self._quotation()
		project = self._create("Quotation", q, with_estimate=0)["project"]
		self.assertFalse(frappe.db.get_value("BOQ", self.boq, "project"))
		made = boq_api.boq_project_options(self.boq)["made"]
		self.assertEqual((made["project"], made["name"]), (project, q))
		self.assertRaises(frappe.ValidationError, boq_api.create_project_from_boq, self.boq, name="Second")
		boq_api.attach_estimate_to_project(self.boq, project)
		self.assertEqual(boq_api.set_up_work_from_boq(self.boq)["tasks"], 3)

	# --- the questions -------------------------------------------------------------------------
	def test_payment_terms_left_out_are_added_later_and_the_price_stays(self):
		q = self._quotation()
		name = self._create("Quotation", q, with_payment_terms=0)["project"]
		billing = billing_api.get_project_billing(name)
		self.assertEqual((billing["milestones"], len(billing["terms_to_add"])), ([], 2))
		value = billing["contract_value"]
		self.assertEqual(len(billing_api.add_offer_terms_to_project(name)["milestones"]), 2)
		billing = billing_api.get_project_billing(name)
		self.assertEqual((billing["contract_value"], billing["terms_to_add"]), (value, []))
		self.assertRaises(frappe.ValidationError, billing_api.add_offer_terms_to_project, name)

	def test_only_the_ticked_groups_are_set_up(self):
		q = self._quotation()
		res = self._create("Quotation", q, group_ids=frappe.as_json([self._groups()["B"]]))
		self.assertEqual(res["work"], {"work_packages": 1, "tasks": 1})
		self.assertRaises(frappe.ValidationError, boq_api.set_up_work_from_boq, self.boq, group_ids="[]")

	def test_quantities_go_into_the_tasks_and_a_lump_sum_stays_in_percent(self):
		group = boq_api.boq_work_plan(self.boq)["groups"][0]
		self.assertEqual((group["new_tasks"], group["new_measured"]), (2, 1))
		project = self._create("Quotation", self._quotation())["project"]
		tasks = {
			t.subject: (t.progress_uom, t.progress_total_qty)
			for t in frappe.get_all(
				"Task",
				filters={"project": project},
				fields=["subject", "progress_uom", "progress_total_qty"],
			)
		}
		self.assertEqual((tasks["Concrete"], tasks["Painting"]), (("Kg", 120), ("Nos", 40)))
		self.assertFalse(tasks["Site set-up"][0])

	def test_quantities_are_left_out_when_not_wanted(self):
		project = self._create("Quotation", self._quotation(), with_quantities=0)["project"]
		self.assertFalse(frappe.db.exists("Task", {"project": project, "progress_uom": ("is", "set")}))

	# --- from the estimate ---------------------------------------------------------------------
	def test_a_bid_not_decided_is_named_and_does_not_price_the_project(self):
		q = self._quotation(won=False)
		options = boq_api.boq_project_options(self.boq)
		self.assertEqual((options["won"], [o["name"] for o in options["undecided"]]), (None, [q]))
		res = boq_api.create_project_from_boq(self.boq, name=f"Job {frappe.generate_hash(length=6)}")
		self.assertEqual(res["contract_value"], 20900)  # the estimate's own price: 19000 + 10%
		# Won afterwards, it joins the project and its price becomes the contract value.
		quotation_api.accept_quotation(q)
		plan = api.offer_project_plan("Quotation", q)
		self.assertEqual((plan["mode"], plan["project"]), ("link", res["project"]))
		self.assertRaises(frappe.ValidationError, self._create, "Quotation", q)
		api.link_offer_to_project("Quotation", q)
		project = frappe.get_doc("Project", res["project"])
		self.assertEqual((project.contract_value, len(project.payment_milestones)), (plan["price"], 2))

	def test_the_estimates_window_asks_for_the_terms_too(self):
		self._quotation()
		self.assertEqual(len(boq_api.boq_project_options(self.boq)["won"]["milestones"]), 2)
		res = boq_api.create_project_from_boq(
			self.boq, name=f"Job {frappe.generate_hash(length=6)}", with_payment_terms=0
		)
		self.assertEqual(len(billing_api.get_project_billing(res["project"])["terms_to_add"]), 2)

	# --- who -----------------------------------------------------------------------------------
	def test_who_may_make_the_project(self):
		q = self._quotation()
		frappe.set_user(self._make_user("Estimator"))
		self.assertEqual(api.offer_project_plan("Quotation", q)["mode"], "create")
		self.assertRaises(frappe.PermissionError, self._create, "Quotation", q)
		frappe.set_user("Administrator")
		frappe.set_user(self._make_user("Director / Owner"))
		self.assertTrue(self._create("Quotation", q)["project"])

	def test_who_sees_a_projects_billing(self):
		project = self._create("Quotation", self._quotation(), with_payment_terms=0)["project"]
		for persona, reads, changes in (
			("Director / Owner", True, True),
			("Accountant", True, False),
			("Site Engineer", False, False),
			("Store Keeper", False, False),
		):
			with self.subTest(persona=persona):
				frappe.set_user("Administrator")
				user = self._make_user(persona)
				doc = frappe.get_doc("Project", project)
				doc.append("custom_team_members", {"user": user})
				doc.save(ignore_permissions=True)
				frappe.set_user(user)
				if reads:
					self.assertEqual(billing_api.get_project_billing(project)["can"]["change_terms"], changes)
				else:
					self.assertRaises(frappe.PermissionError, billing_api.get_project_billing, project)
				if not changes:
					self.assertRaises(frappe.PermissionError, billing_api.add_offer_terms_to_project, project)

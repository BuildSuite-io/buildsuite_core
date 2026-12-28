# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""How a project is billed (prototype S538): payment stages, progress claims or both; what each
refuses, changing it, invoicing a stage, the stages' share coming off the claims once, a bill every
month, and who may."""

import frappe
from frappe.utils import add_days, add_months, flt, getdate, nowdate

from buildsuite_core.api import boq as boq_api
from buildsuite_core.api import client_bill as claims_api
from buildsuite_core.api import invoice as invoice_api
from buildsuite_core.api import project_billing as api
from buildsuite_core.print_formats import _FORMATS
from buildsuite_core.tests import test_offer_project as offers
from buildsuite_core.utils import client_claim
from buildsuite_core.utils.project_billing import BOTH, CLAIMS, STAGES, claim_stage_share, claimed_so_far

SIGNING = {"payment_milestone": "Advance", "payable": "On signing", "percentage": 10}
RUNNING = {"payment_milestone": "Work done", "payable": "Running bills", "percentage": 90}


class TestProjectBilling(offers.TestOfferProject):
	"""The estimate of TestOfferProject: planned 19,000 with a 10% margin, so a contract of 20,900.
	Only its builders are used here, not its tests."""

	for _name in dir(offers.TestOfferProject):
		if _name.startswith("test_"):
			locals()[_name] = None

	def _project(self, method=None, *stages):
		name = boq_api.create_project_from_boq(
			self.boq, name=f"Billing {frappe.generate_hash(length=6)}", billing_method=method
		)["project"]
		for values in stages:
			api.save_payment_stage(name, dict(values))
		return name

	def _row(self, project, title):
		rows = api.get_project_billing(project)["milestones"]
		return next(r for r in rows if r["payment_milestone"] == title)

	def _claim(self, project, code="A1", pct=50, certify=True):
		task = frappe.db.get_value(
			"BOQ Item", {"boq": client_claim.approved_boq(project), "code": code}, "task"
		)
		self._file_tpe(task, pct)
		name = claims_api.create_client_bill(project, retention_percent=5)["name"]
		if certify:
			claims_api.submit_client_bill(name)
			claims_api.certify_client_bill(name, [])
		return frappe.get_doc("Client Bill", name)

	# --- one way or the other ------------------------------------------------------------------
	def test_each_method_refuses_the_other(self):
		project = self._project(STAGES, SIGNING)
		self.assertIn("payment stages", claims_api.new_claim_defaults(project)["blocker"])
		self.assertRaises(frappe.ValidationError, self._claim, project)
		row = self._row(project, "Advance")
		self.assertEqual((row["state"], row["amount"]), ("Ready to Bill", 2090))
		api.set_billing_method(project, CLAIMS)
		self.assertFalse(api.get_project_billing(project)["can"]["invoice"])
		self.assertRaises(frappe.ValidationError, api.invoice_payment_stage, project, row["name"])
		self.assertFalse(claims_api.new_claim_defaults(project)["blocker"])

	def test_what_is_billed_is_never_left_out(self):
		project = self._project(STAGES, SIGNING)
		row = self._row(project, "Advance")["name"]
		api.invoice_payment_stage(project, row)
		self.assertRaises(frappe.ValidationError, api.set_billing_method, project, CLAIMS)
		self.assertEqual(api.set_billing_method(project, BOTH)["method"], BOTH)
		self._claim(project, certify=False)
		self.assertRaises(frappe.ValidationError, api.set_billing_method, project, STAGES)
		self.assertRaises(frappe.ValidationError, api.set_billing_method, project, "Weekly")
		# The same rules when the project is saved any other way.
		doc = frappe.get_doc("Project", project)
		doc.custom_billing_method = CLAIMS
		self.assertRaises(frappe.ValidationError, doc.save)
		doc.reload()
		doc.custom_billing_method = None
		doc.save()
		self.assertEqual(doc.custom_billing_method, BOTH)

	def test_a_project_from_before_the_choice_is_read_from_what_is_on_it(self):
		project = self._project(STAGES, SIGNING)

		def method():
			frappe.db.set_value("Project", project, "custom_billing_method", None)
			return api.get_project_billing(project)["method"]

		self.assertEqual(method(), STAGES)
		api.save_payment_stage(project, RUNNING)
		self.assertEqual(method(), BOTH)
		for row in api.get_project_billing(project)["milestones"]:
			api.remove_payment_stage(project, row["name"])
		self.assertIsNone(method())
		self._claim(project)
		self.assertEqual(method(), CLAIMS)

	def test_the_method_follows_payment_terms_it_no_longer_fits(self):
		project = self._project()
		self.assertEqual(api.get_project_billing(project)["method"], CLAIMS)
		self.assertEqual(api.save_payment_stage(project, SIGNING)["method"], STAGES)
		self.assertEqual(api.save_payment_stage(project, RUNNING)["method"], BOTH)
		self.assertRaises(frappe.ValidationError, api.set_billing_method, project, STAGES)

	def test_a_project_from_a_won_quotation_follows_its_terms(self):
		q = self._quotation()
		project = self._create("Quotation", q)["project"]
		billing = api.get_project_billing(project)
		self.assertEqual((billing["method"], billing["split"]["percent"]), (STAGES, 100))

	def test_the_method_picked_in_the_window_is_kept(self):
		q = self._quotation()
		project = self._create("Quotation", q, billing_method=BOTH)["project"]
		self.assertEqual(api.get_project_billing(project)["method"], BOTH)
		# Its stages are the whole contract, so there is nothing to claim.
		self.assertIn("whole contract", claims_api.new_claim_defaults(project)["blocker"])

	def test_the_parent_billed_another_way_is_named(self):
		project = self._project(CLAIMS)
		frappe.db.set_value("Project", project, "is_group", 1)
		child = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": f"Block {frappe.generate_hash(length=6)}",
				"parent_project": project,
				"company": self.company,
				"custom_billing_method": STAGES,
			}
		).insert(ignore_permissions=True)
		for one, other in ((project, child.name), (child.name, project)):
			self.assertEqual([o["name"] for o in api.get_project_billing(one)["overlap"]], [other])
		api.set_billing_method(project, STAGES)
		self.assertEqual(api.get_project_billing(project)["overlap"], [])

	# --- payment stages ------------------------------------------------------------------------
	def test_a_stage_comes_due_by_stage_date_and_sign_off(self):
		project = self._project(STAGES)
		task = frappe.db.get_value("BOQ Item", {"boq": self.boq, "code": "A1"}, "task")
		stage = frappe.get_doc(
			{
				"doctype": "Stage Planning",
				"stage_name": "Structure",
				"project": project,
				"stage_planning_tasks": [{"task": task}],
			}
		).insert(ignore_permissions=True)
		later = add_days(nowdate(), 5)
		for title, values in (
			("By name", {"payable": "Stage completes", "stage_planning": stage.name, "client_sign_off": 1}),
			("Later", {"payable": "On a date", "due_date": later}),
			("Today", {"payable": "On a date", "due_date": nowdate()}),
			("No stage", {"payable": "Stage completes"}),
		):
			api.save_payment_stage(project, {"payment_milestone": title, "percentage": 10, **values})
		state = lambda title: self._row(project, title)["state"]  # noqa: E731
		self.assertEqual(
			[state(x) for x in ("By name", "Later", "Today", "No stage")],
			["Pending", "Pending", "Ready to Bill", "Needs a Stage"],
		)
		# Payment terms name the stage before the project has it: matched by name.
		row = self._row(project, "By name")["name"]
		frappe.db.set_value("BuildSuite Payment Milestone", row, "stage_planning", None)
		self._file_tpe(task, 100)
		self.assertEqual(state("By name"), "Awaiting Sign-off")
		self.assertRaises(frappe.ValidationError, api.invoice_payment_stage, project, row)
		api.sign_off_payment_stage(project, row)
		self.assertEqual(state("By name"), "Ready to Bill")
		api.sign_off_payment_stage(project, row, signed_off=0)
		self.assertEqual(state("By name"), "Awaiting Sign-off")

	def test_an_invoice_for_a_stage(self):
		project = self._project(STAGES, SIGNING)
		row = self._row(project, "Advance")["name"]
		invoice = api.invoice_payment_stage(project, row)["invoice"]
		si = frappe.get_doc("Sales Invoice", invoice)
		self.assertEqual((si.docstatus, si.net_total, si.customer), (0, 2090, self.customer))
		self.assertEqual(self._row(project, "Advance")["state"], "Invoice Drafted")
		self.assertRaises(frappe.ValidationError, api.invoice_payment_stage, project, row)
		# Billed, so it stays as it is; a new contract value does not change what was invoiced.
		self.assertRaises(frappe.ValidationError, api.remove_payment_stage, project, row)
		self.assertRaises(frappe.ValidationError, api.save_payment_stage, project, {"percentage": 5}, row)
		doc = frappe.get_doc("Project", project)
		doc.payment_milestones = []
		self.assertRaises(frappe.ValidationError, doc.save)
		api.set_contract_value(project, 50000)
		self.assertEqual(self._row(project, "Advance")["amount"], 2090)
		invoice_api.submit_invoice(invoice)
		self.assertEqual(self._row(project, "Advance")["state"], "Invoiced")
		frappe.db.set_value("Sales Invoice", invoice, "due_date", add_days(nowdate(), -1))
		self.assertEqual(self._row(project, "Advance")["state"], "Overdue")
		frappe.db.set_value("Sales Invoice", invoice, "outstanding_amount", 0)
		self.assertEqual(self._row(project, "Advance")["state"], "Paid")
		frappe.db.set_value("Sales Invoice", invoice, "docstatus", 2)
		self.assertEqual(self._row(project, "Advance")["state"], "Ready to Bill")

	def test_a_bill_every_month(self):
		project = self._project(STAGES)
		api.set_contract_value(project, 100000)
		first = getdate("2026-01-31")
		rows = api.add_monthly_stages(project, "Fee", str(first), 12, 100)["milestones"]
		self.assertEqual(len(rows), 12)
		self.assertEqual(flt(sum(r["amount"] for r in rows), 2), 100000)
		self.assertAlmostEqual(sum(r["percentage"] for r in rows), 100, places=4)
		self.assertEqual([r["due_on"] for r in rows[:3]], [getdate(add_months(first, i)) for i in range(3)])
		self.assertRaises(frappe.ValidationError, api.add_monthly_stages, project, "Fee", nowdate(), 12, 5)
		api.remove_payment_stage(project, rows[0]["name"])
		for months, share in ((1, 5), (61, 5), (12, 0), (12, 50)):
			with self.subTest(months=months, share=share):
				self.assertRaises(
					frappe.ValidationError, api.add_monthly_stages, project, "Fee", nowdate(), months, share
				)

	def test_stages_do_not_pass_the_contract(self):
		project = self._project(STAGES, SIGNING)
		self.assertRaises(
			frappe.ValidationError,
			api.save_payment_stage,
			project,
			{"payment_milestone": "Rest", "payable": "On signing", "percentage": 95},
		)

	# --- stages and claims ---------------------------------------------------------------------
	def test_the_advance_comes_off_the_claims_once(self):
		project = self._project(BOTH)
		draft = self._claim(project, certify=False)
		self.assertEqual(draft.stage_share_percent, 0)
		api.save_payment_stage(project, SIGNING)
		draft.reload()  # a draft takes the share when the advance is added
		self.assertEqual((draft.stage_share_percent, draft.gross, draft.stage_deduction), (10, 6600, 660))
		self.assertEqual(draft.net_claimable, 6600 - 660 - 330)
		claims_api.submit_client_bill(draft.name)
		claims_api.certify_client_bill(draft.name, [])
		invoice = claims_api.create_invoice_from_client_bill(draft.name)["invoice"]
		si = frappe.get_doc("Sales Invoice", invoice)
		self.assertAlmostEqual(si.net_total, 5610, places=2)
		self.assertIn("payment stages 10%", si.terms)
		for code in ("A1", "A2", "B1"):
			self._claim(project, code, 100)
		stages = api.get_project_billing(project)["split"]["stages"]
		self.assertAlmostEqual(stages + claimed_so_far(project), 20900, places=1)

	def test_a_method_changed_part_way_still_comes_to_the_contract(self):
		project = self._project(CLAIMS)
		self._claim(project, pct=100)  # 13,200 billed in full, before there was an advance
		self.assertEqual(api.save_payment_stage(project, SIGNING)["method"], BOTH)
		self.assertGreater(claim_stage_share(project), 10)
		self._claim(project, "A2", 100)
		self._claim(project, "B1", 100)
		self.assertAlmostEqual(2090 + claimed_so_far(project), 20900, places=1)

	def test_the_client_sees_what_comes_off(self):
		project = self._project(BOTH, SIGNING)
		claim = self._claim(project)
		template = next(f["html"] for f in _FORMATS if f["doc_type"] == "Client Bill")
		html = frappe.render_template(template, {"doc": claim})
		self.assertIn("Billed as payment stages", html)

	# --- who may -------------------------------------------------------------------------------
	def test_who_may_read_change_and_invoice(self):
		project = self._project(STAGES, SIGNING)
		row = self._row(project, "Advance")["name"]
		for persona, reads, method, terms, invoices in (
			("Director / Owner", True, True, True, True),
			("Project Manager", True, True, False, False),
			("Quantity Surveyor", True, False, False, False),
			("Accountant", True, False, False, True),
			("Site Engineer", False, False, False, False),
			("Estimator", False, False, False, False),
		):
			with self.subTest(persona=persona):
				frappe.set_user("Administrator")
				user = self._make_user(persona)
				doc = frappe.get_doc("Project", project)
				doc.append("custom_team_members", {"user": user})
				doc.save(ignore_permissions=True)
				frappe.set_user(user)
				if not reads:
					self.assertRaises(frappe.PermissionError, api.get_project_billing, project)
				else:
					can = api.get_project_billing(project)["can"]
					self.assertEqual(
						(can["change_method"], can["change_terms"], can["invoice"]), (method, terms, invoices)
					)
				if not method:
					self.assertRaises(frappe.PermissionError, api.set_billing_method, project, BOTH)
				if not terms:
					for call in (
						lambda: api.save_payment_stage(project, SIGNING),
						lambda: api.remove_payment_stage(project, row),
						lambda: api.add_monthly_stages(project, "Fee", nowdate(), 2, 5),
						lambda: api.set_contract_value(project, 1),
						lambda: api.sign_off_payment_stage(project, row),
					):
						self.assertRaises(frappe.PermissionError, call)
				if invoices:
					invoice = api.invoice_payment_stage(project, row)["invoice"]
					frappe.set_user("Administrator")
					frappe.delete_doc("Sales Invoice", invoice, force=True)
				else:
					self.assertRaises(frappe.PermissionError, api.invoice_payment_stage, project, row)

# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Claims to the client (Client Bill; prototype S529, S530): lines from the approved estimate at the
quantity done, submit / certify / withdraw / reopen, work the client cut claimed again, retention,
the invoice and the state read from it, prices from a won quotation or tender or by margin, across a
BOQ revision, what never reaches the print, and who may."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, nowdate

from buildsuite_core.api import boq as boq_api
from buildsuite_core.api import client_bill as api
from buildsuite_core.api import invoice as invoice_api
from buildsuite_core.api import offer_project
from buildsuite_core.tests import test_offer_project as offers
from buildsuite_core.utils import client_claim


class TestClientBill(offers.TestOfferProject):
	"""Shares the estimate of TestOfferProject: A1 Concrete 120 Kg at 100, A2 Site set-up 1 lump sum
	at 5000, B1 Painting 40 Nos at 50, margin 10%."""

	def setUp(self):
		super().setUp()
		self.project = boq_api.create_project_from_boq(
			self.boq, name=f"Claim {frappe.generate_hash(length=6)}", with_quantities=0
		)["project"]

	def _progress(self, code, pct):
		task = frappe.db.get_value(
			"BOQ Item", {"boq": client_claim.approved_boq(self.project), "code": code}, "task"
		)
		return self._file_tpe(task, pct)

	def _claim(self, **values):
		return api.create_client_bill(self.project, **values)["name"]

	def _lines(self, name):
		return {line.code: line for line in frappe.get_doc("Client Bill", name).lines}

	def _certify(self, name, *lines):
		api.submit_client_bill(name)
		return api.certify_client_bill(
			name, [dict(zip(("code", "certified_qty_to_date", "reason"), x, strict=False)) for x in lines]
		)

	# --- raising -------------------------------------------------------------------------------
	def test_a_claim_takes_the_work_done_from_the_tasks(self):
		self._progress("A1", 50)
		name = self._claim(retention_percent=10)
		lines = self._lines(name)
		self.assertEqual(list(lines), ["A1"])  # the others have no progress yet
		line = lines["A1"]
		self.assertEqual(
			(line.claimed_qty_to_date, line.progress_source, line.valuation),
			(60, "Task progress", "Quantity"),
		)
		self.assertEqual((line.price_source, line.cost_rate, line.rate), ("Margin", 100, 110))
		doc = frappe.get_doc("Client Bill", name)
		self.assertEqual((doc.gross, doc.retention_amount, doc.net_claimable), (6600, 660, 5940))
		self.assertEqual([x["code"] for x in api.get_client_bill(name)["addable"]], ["A2", "B1"])
		customer, customer_name = frappe.db.get_value("Client Bill", name, ["customer", "customer_name"])
		self.assertTrue(customer_name)
		self.assertEqual(customer_name, frappe.db.get_value("Customer", customer, "customer_name"))

	def test_certified_measurement_comes_first_in_the_lines_own_unit(self):
		self._progress("A1", 50)
		for uom, qty, deduct in (("Kg", 80, 0), ("Kg", 5, 1), ("Nos", 9, 0)):
			self._measure("A1", uom, qty, deduct)
		line = self._lines(self._claim())["A1"]
		self.assertEqual((line.claimed_qty_to_date, line.progress_source), (75, "Measurement"))

	def _measure(self, code, uom, qty, deduct):
		mb = frappe.get_doc(
			{
				"doctype": "Measurement Book",
				"project": self.project,
				"status": "Certified",
				"entries": [
					{
						"cost_code_type": "Item",
						"cost_code_item": code,
						"uom": uom,
						"quantity": qty,
						"is_deduction": deduct,
					}
				],
			}
		)
		mb.set_new_name()
		mb.db_insert()
		for i, row in enumerate(mb.entries, 1):
			row.update({"parent": mb.name, "parenttype": mb.doctype, "parentfield": "entries", "idx": i})
			row.set_new_name()
			row.db_insert()

	def test_one_open_claim_and_only_with_an_approved_estimate(self):
		self._progress("A1", 50)
		self._claim()
		self.assertTrue(api.new_claim_defaults(self.project)["blocker"])
		self.assertRaises(frappe.ValidationError, self._claim)
		bare = self._make_project(company=self.company).name
		self.assertRaises(frappe.ValidationError, api.create_client_bill, bare)

	def test_quantity_and_percent_are_one_figure(self):
		name = self._claim()
		api.update_client_bill(name, add=["A2"])
		line = self._lines(name)["A2"]
		self.assertEqual(line.valuation, "Percent")  # a lump sum has nothing to measure
		api.update_client_bill(name, line={"code": "A2", "claimed_qty_to_date": 1 / 3})
		self.assertAlmostEqual(self._lines(name)["A2"].this_period_amount, 5500 / 3, places=1)

	def test_a_measurement_sheet_sets_the_quantity(self):
		name = self._claim()
		api.update_client_bill(name, add=["A1"])
		api.update_client_bill(
			name,
			line={"code": "A1"},
			sheet=[
				{"description": "Bay 1", "nos": 2, "length": 10, "breadth": 2, "depth": ""},
				{"description": "Opening", "nos": 1, "length": 4, "is_deduction": 1},
				{"description": "Empty"},
			],
		)
		self.assertEqual(self._lines(name)["A1"].claimed_qty_to_date, 36)
		api.update_client_bill(name, line={"code": "A1", "claimed_qty_to_date": 50})
		doc = frappe.get_doc("Client Bill", name)
		self.assertEqual((doc.lines[0].claimed_qty_to_date, doc.measurements), (50, []))

	# --- the client's answer -------------------------------------------------------------------
	def test_the_next_claim_starts_from_what_was_certified(self):
		self._progress("A1", 50)
		name = self._claim(retention_percent=0)
		api.submit_client_bill(name)
		self.assertEqual(api.withdraw_client_bill(name)["state"], "Draft")
		api.submit_client_bill(name)
		for bad in (
			[{"code": "A1", "certified_qty_to_date": 50}],
			[{"code": "A1", "certified_qty_to_date": 61}],
		):
			self.assertRaises(frappe.ValidationError, api.certify_client_bill, name, bad)
		self.assertRaises(
			frappe.ValidationError, api.certify_client_bill, name, [], certified_on=add_days(nowdate(), 1)
		)
		res = api.certify_client_bill(
			name, [{"code": "A1", "certified_qty_to_date": 50, "reason": "Bay 3 not cured"}]
		)
		self.assertEqual((res["state"], res["doc"]["certified_gross"]), ("Partly Certified", 5500))
		# 10 were cut: they are claimed again with the next progress.
		self._progress("A1", 75)
		line = self._lines(self._claim())["A1"]
		self.assertEqual((line.previous_qty, line.claimed_qty_to_date, line.this_period_qty), (50, 90, 40))
		self.assertEqual((line.price_source, line.rate), ("Certified Before", 110))
		self.assertRaises(
			frappe.ValidationError, api.reopen_client_bill, name
		)  # a later claim is built on it

	def test_a_certificate_can_be_undone_until_it_is_invoiced(self):
		self._progress("A1", 50)
		name = self._claim()
		self._certify(name)
		res = api.reopen_client_bill(name)
		self.assertEqual((res["state"], res["doc"]["certified_gross"]), ("Submitted", 0))
		api.certify_client_bill(name, [])
		api.create_invoice_from_client_bill(name)
		self.assertRaises(frappe.ValidationError, api.reopen_client_bill, name)

	def test_nothing_to_claim_is_not_submitted(self):
		self._progress("A1", 50)
		self._certify(self._claim())
		name = self._claim()
		self.assertRaises(frappe.ValidationError, api.submit_client_bill, name)

	def test_a_submitted_claim_is_locked(self):
		self._progress("A1", 50)
		name = self._claim()
		api.submit_client_bill(name)
		self.assertRaises(
			frappe.ValidationError,
			api.update_client_bill,
			name,
			line={"code": "A1", "claimed_qty_to_date": 1},
		)
		doc = frappe.get_doc("Client Bill", name)
		doc.lines[0].rate = 999
		self.assertRaises(frappe.ValidationError, doc.save)
		self.assertRaises(frappe.ValidationError, frappe.delete_doc, "Client Bill", name)

	# --- the invoice ---------------------------------------------------------------------------
	def test_the_invoice_is_the_certified_amount_less_retention(self):
		self._progress("A1", 50)
		self._progress("A2", 33)
		name = self._claim(retention_percent=5)
		self._certify(name)
		doc = frappe.get_doc("Client Bill", name)
		invoice = api.create_invoice_from_client_bill(name)["invoice"]
		si = frappe.get_doc("Sales Invoice", invoice)
		self.assertAlmostEqual(si.net_total, doc.certified_net, places=2)
		self.assertAlmostEqual(doc.certified_net, (6600 + 1815) * 0.95, places=2)
		self.assertEqual((si.docstatus, si.customer, si.custom_client_bill), (0, self.customer, name))
		self.assertEqual(api.get_client_bill(name)["state"], "Invoice Drafted")
		self.assertRaises(frappe.ValidationError, api.create_invoice_from_client_bill, name)
		invoice_api.submit_invoice(invoice)
		self.assertEqual(api.claim_states([name])[name], "Invoiced")
		frappe.db.set_value("Sales Invoice", invoice, "outstanding_amount", 100)
		self.assertEqual(api.claim_states([name])[name], "Partly Paid")
		frappe.db.set_value("Sales Invoice", invoice, "outstanding_amount", 0)
		self.assertEqual(api.claim_states([name])[name], "Paid")
		sums = api.get_project_claims(self.project)["sums"]
		self.assertEqual((sums["certified"], sums["unclaimed"]), (doc.certified_gross, 0))
		self.assertAlmostEqual(sums["received"], flt(si.rounded_total) or flt(si.grand_total), places=2)

	# --- prices --------------------------------------------------------------------------------
	def test_the_overall_margin_and_a_lines_own(self):
		self._progress("A1", 50)
		self._progress("B1", 50)
		name = self._claim()
		api.update_client_bill(name, line={"code": "B1", "margin_percent": 40})
		api.update_client_bill(name, header={"margin_percent": 20})
		rates = {code: line.rate for code, line in self._lines(name).items()}
		self.assertEqual(rates, {"A1": 120, "B1": 70})
		api.update_client_bill(name, line={"code": "A1", "rate": 133.33})
		self.assertEqual(self._lines(name)["A1"].rate, 133.33)
		api.update_client_bill(name, line={"code": "B1", "margin_percent": ""})
		self.assertEqual(self._lines(name)["B1"].rate, 60)

	def test_the_won_quotation_prices_the_lines(self):
		frappe.db.set_value("BOQ", self.boq, "project", None)
		q = self._quotation(terms=False)
		project = self._create("Quotation", q)["project"]
		self.project = project
		self._progress("A1", 50)
		name = self._claim()
		line = self._lines(name)["A1"]
		self.assertEqual((line.price_source, line.offer, line.rate), ("Offer", q, 110))
		self.assertRaises(
			frappe.ValidationError, api.update_client_bill, name, line={"code": "A1", "margin_percent": 50}
		)

	def test_a_tender_priced_by_group_gives_each_line_its_mark_up(self):
		frappe.db.set_value("BOQ", self.boq, "project", None)
		frappe.db.set_value("BOQ", self.boq, "margin_rate", 25)
		name = boq_api.create_bid_from_boq(
			self.boq, "Tender", "group", submission_deadline=add_days(nowdate(), 30)
		)["name"]
		from buildsuite_core.api import tender as tender_api

		for status in ("Submitted", "Awarded"):
			tender_api.set_tender_status(name, status)
		self.project = self._create(offers.TENDER, name)["project"]
		self._progress("A1", 50)
		line = self._lines(self._claim())["A1"]
		self.assertEqual((line.price_source, line.offer, line.rate), ("Offer", name, 125))

	def test_a_revision_of_the_boq_keeps_what_was_certified(self):
		self._progress("A1", 50)
		self._certify(self._claim())
		revision = boq_api.create_revision(self.boq)
		boq_api.approve_boq(revision)
		name = self._claim()
		api.update_client_bill(name, add=["A1"])
		line = self._lines(name)["A1"]
		self.assertEqual((line.previous_qty, line.price_source), (60, "Certified Before"))
		self.assertEqual(frappe.db.get_value("BOQ Item", line.boq_item, "boq"), revision)

	# --- the name and the print ----------------------------------------------------------------
	def test_the_sites_name_for_it_and_the_print(self):
		from frappe.www.printview import get_html_and_style

		from buildsuite_core.api.core_settings import set_client_claim_label
		from buildsuite_core.print_formats import seed_print_formats

		seed_print_formats()
		set_client_claim_label("RA Bill")
		self._progress("A1", 50)
		name = self._claim()
		api.update_client_bill(name, header={"margin_percent": 37})
		self.assertEqual(api.get_client_bill(name)["label"], "RA Bill")
		html = get_html_and_style("Client Bill", name, print_format="BuildSuite Claim to Client")["html"]
		self.assertIn("RA Bill", html)
		self.assertIn("137", html)
		for ours in ("Margin", "margin_percent", "37%", "₹ 100.00<", "Estimate"):
			self.assertNotIn(ours, html.split('class="bs-print"')[-1])
		self.assertRaises(frappe.ValidationError, set_client_claim_label, "Invoice")

	# --- who -----------------------------------------------------------------------------------
	def test_who_may_raise_read_and_invoice(self):
		self._progress("A1", 50)
		for persona, raises, reads, invoices in (
			("Project Manager", True, True, False),
			("Quantity Surveyor", True, True, False),
			("Accountant", False, True, True),
			("Site Engineer", False, False, False),
			("Estimator", False, False, False),
		):
			with self.subTest(persona=persona):
				frappe.set_user("Administrator")
				for open_claim in frappe.get_all("Client Bill", {"project": self.project}, pluck="name"):
					frappe.db.set_value("Client Bill", open_claim, "status", "Draft")
					frappe.delete_doc("Client Bill", open_claim, force=True)
				user = self._make_user(persona)
				doc = frappe.get_doc("Project", self.project)
				doc.append("custom_team_members", {"user": user})
				doc.save(ignore_permissions=True)
				frappe.set_user(user)
				if raises:
					name = self._claim()
				else:
					self.assertRaises(frappe.PermissionError, self._claim)
					frappe.set_user("Administrator")
					name = self._claim()
					frappe.set_user(user)
				if reads:
					self.assertEqual(api.get_client_bill(name)["can"]["edit"], raises)
					self.assertEqual(len(api.get_project_claims(self.project)["claims"]), 1)
				else:
					self.assertRaises(frappe.PermissionError, api.get_client_bill, name)
					self.assertRaises(frappe.PermissionError, api.get_project_claims, self.project)
				if not raises:
					self.assertRaises(frappe.PermissionError, api.submit_client_bill, name)
				frappe.set_user("Administrator")
				self._certify(name)
				frappe.set_user(user)
				if invoices:
					self.assertTrue(api.create_invoice_from_client_bill(name)["invoice"])
				else:
					self.assertRaises(frappe.PermissionError, api.create_invoice_from_client_bill, name)


# The offer's own tests run in their module, not again here.
for _name in [n for n in dir(offers.TestOfferProject) if n.startswith("test_")]:
	setattr(TestClientBill, _name, None)


class TestClientClaimsShortcut(IntegrationTestCase):
	def test_the_patch_gives_an_existing_site_the_tile_once(self):
		from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace import seed_workspaces as seed
		from buildsuite_core.patches import add_client_claims_shortcut

		where = {"workspace": "project-finance", "route": "/client-bills"}
		key = seed.shortcut_key("Client Claims")
		frappe.db.delete(seed.SHORTCUT, where)
		seed._set_seeded("project-finance", seed.get_seeded("project-finance") - {key})

		add_client_claims_shortcut.execute()
		self.assertEqual(frappe.db.count(seed.SHORTCUT, where), 1)

		# A site that takes the tile off keeps it off.
		frappe.db.delete(seed.SHORTCUT, where)
		add_client_claims_shortcut.execute()
		self.assertEqual(frappe.db.count(seed.SHORTCUT, where), 0)

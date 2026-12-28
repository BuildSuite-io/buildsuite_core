# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BOQ: totals roll-up, cascade delete, sub-item rate snapshot, Assembly explosion,
revisions, approve-supersede and actuals recompute."""

import frappe

from buildsuite_core.api import boq as api
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestBOQ(BuildSuiteTestCase):
	def _boq(self, project):
		return frappe.get_doc(
			{"doctype": "BOQ", "project": project, "title": "UAT BOQ", "margin_rate": 10, "tax_rate": 18}
		).insert(ignore_permissions=True)

	def _group(self, boq):
		return frappe.get_doc(
			{"doctype": "BOQ Group", "boq": boq, "code": "A", "group_name": "Civil"}
		).insert(ignore_permissions=True)

	def _item(self, boq, group, qty, rate, **kw):
		return frappe.get_doc(
			{
				"doctype": "BOQ Item",
				"boq": boq,
				"boq_group": group,
				"code": kw.pop("code", f"A.{frappe.generate_hash(length=3)}"),
				"description": "x",
				"unit": "Nos",
				"planned_qty": qty,
				"rate": rate,
				**kw,
			}
		).insert(ignore_permissions=True)

	def _rate_master(self, rate=100):
		h = frappe.generate_hash(length=5)
		return frappe.get_doc(
			{
				"doctype": "Construction Rate Master",
				"rate_code": f"ZZ-{h}",
				"rate_name": "Z",
				"category": "Material",
				"uom": "Nos",
				"current_rate": rate,
			}
		).insert(ignore_permissions=True)

	# --- roll-up + cascade ----------------------------------------------
	def test_totals_rollup(self):
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		g = self._group(b.name)
		self._item(b.name, g.name, 10, 100)  # 1000
		self._item(b.name, g.name, 5, 200)  # 1000
		b.reload()
		self.assertEqual(b.planned_amount, 2000)
		self.assertEqual(b.margin_amount, 200)
		self.assertEqual(b.tax_amount, 396)  # (2000+200)*18%
		self.assertEqual(b.total, 2596)
		self.assertTrue(b.wp_summaries)
		self.assertAlmostEqual(sum(r.total for r in b.wp_summaries), 2596, places=2)

	# --- project-scope guard on Task / Work Package links ----------------
	def _other_project(self):
		# A second project with a distinct name (base `_make_project` reuses one
		# hash per test, which would collide on the unique project_name).
		h = frappe.generate_hash(length=6)
		return frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": f"UAT {h}",
				"custom_project_id": f"UAT-{h}",
				"project_status": "Ongoing",
				"company": self.company,
			}
		).insert(ignore_permissions=True)

	def _work_package(self, project, name="WP"):
		return frappe.get_doc(
			{
				"doctype": "Work Package",
				"project": project,
				"work_package_name": name,
				"code": f"{name}-{frappe.generate_hash(length=4)}",
			}
		).insert(ignore_permissions=True)

	def test_item_rejects_cross_project_work_package(self):
		# A BOQ Item may only tag a Work Package from the BOQ's own project.
		pa = self._make_project(company=self.company)
		pb = self._other_project()
		b = self._boq(pa.name)
		g = self._group(b.name)
		with self.assertRaises(frappe.ValidationError):
			self._item(b.name, g.name, 1, 1, work_package=self._work_package(pb.name).name)
		# same-project Work Package is accepted
		self._item(b.name, g.name, 1, 1, work_package=self._work_package(pa.name).name)

	def test_item_rejects_cross_project_task(self):
		# A BOQ Item may only link a Task from the BOQ's own project.
		pa = self._make_project(company=self.company)
		pb = self._other_project()
		b = self._boq(pa.name)
		g = self._group(b.name)
		with self.assertRaises(frappe.ValidationError):
			self._item(b.name, g.name, 1, 1, task=self._make_task(pb.name).name)
		# same-project Task is accepted
		self._item(b.name, g.name, 1, 1, task=self._make_task(pa.name).name)

	def test_cascade_delete(self):
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		g = self._group(b.name)
		it = self._item(b.name, g.name, 1, 1)
		frappe.get_doc(
			{
				"doctype": "BOQ Sub Item",
				"boq": b.name,
				"boq_item": it.name,
				"description": "s",
				"qty_per_unit": 1,
			}
		).insert(ignore_permissions=True)
		frappe.delete_doc("BOQ", b.name, force=True, ignore_permissions=True)
		self.assertEqual(frappe.db.count("BOQ Group", {"boq": b.name}), 0)
		self.assertEqual(frappe.db.count("BOQ Item", {"boq": b.name}), 0)
		self.assertEqual(frappe.db.count("BOQ Sub Item", {"boq": b.name}), 0)

	def test_subitem_rate_snapshot(self):
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		g = self._group(b.name)
		it = self._item(b.name, g.name, 1, 1)
		rm = self._rate_master(rate=750)
		si = frappe.get_doc(
			{
				"doctype": "BOQ Sub Item",
				"boq": b.name,
				"boq_item": it.name,
				"rate_master": rm.name,
				"description": "s",
				"qty_per_unit": 2,
			}
		).insert(ignore_permissions=True)
		si.reload()
		self.assertEqual(si.rate, 750)
		self.assertEqual(si.amount, 1500)

	# --- explosion ------------------------------------------------------
	def test_explode_item(self):
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		g = self._group(b.name)
		rm = self._rate_master(rate=100)
		asm = frappe.get_doc(
			{
				"doctype": "Assembly",
				"assembly_code": f"ZZA-{frappe.generate_hash(length=4)}",
				"assembly_name": "A",
				"uom": "Nos",
				"components": [{"resource": rm.name, "coefficient": 3}],
			}
		).insert(ignore_permissions=True)
		it = self._item(b.name, g.name, 4, 0, assembly=asm.name, driving_qty=4)
		api.explode_item(it.name)
		it.reload()
		self.assertEqual(it.quantity_source, "Assembly")
		self.assertEqual(it.rate, asm.rate_per_unit)  # 3*100 = 300
		subs = frappe.get_all("BOQ Sub Item", filters={"boq_item": it.name}, fields=["qty", "qty_per_unit"])
		self.assertEqual(len(subs), 1)
		self.assertEqual(subs[0].qty, 12)  # 3 * 4
		# idempotent
		api.explode_item(it.name)
		self.assertEqual(frappe.db.count("BOQ Sub Item", {"boq_item": it.name}), 1)

	# --- revisions + workflow ------------------------------------------
	def test_create_revision_clones_tree(self):
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		g = self._group(b.name)
		self._item(b.name, g.name, 2, 50)
		new = api.create_revision(b.name)
		nb = frappe.get_doc("BOQ", new)
		self.assertEqual(nb.revision, b.revision + 1)
		self.assertEqual(nb.base_revision, b.name)
		self.assertEqual(nb.status, "Draft")
		self.assertEqual(frappe.db.count("BOQ Item", {"boq": new}), 1)
		self.assertEqual(nb.planned_amount, 100)

	def test_approve_supersedes_sibling(self):
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		api.submit_boq(b.name)
		api.approve_boq(b.name)
		new = api.create_revision(b.name)
		api.submit_boq(new)
		api.approve_boq(new)
		self.assertEqual(frappe.db.get_value("BOQ", b.name, "status"), "Superseded")
		self.assertEqual(frappe.db.get_value("BOQ", new, "status"), "Approved")

	# --- project-less estimates -----------------------------------------
	def test_estimate_without_project_anchors_default_company(self):
		# A BOQ priced before the work is won has no project; its company falls back to the
		# default company rather than failing the mandatory-project check (now relaxed).
		from buildsuite_core.utils.project import default_company

		b = frappe.get_doc({"doctype": "BOQ", "title": "Unwon estimate", "status": "Draft"}).insert(
			ignore_permissions=True
		)
		self.assertFalse(b.project)
		self.assertEqual(b.company, default_company())

	def test_approve_estimate_does_not_supersede_other_estimates(self):
		# Estimates aren't revisions of one another, so approving one must leave every other
		# project-less estimate untouched (a blank project must not group them).
		a = frappe.get_doc({"doctype": "BOQ", "title": "Estimate A", "status": "Draft"}).insert(
			ignore_permissions=True
		)
		b = frappe.get_doc({"doctype": "BOQ", "title": "Estimate B", "status": "Draft"}).insert(
			ignore_permissions=True
		)
		api.submit_boq(a.name)
		api.approve_boq(a.name)
		api.submit_boq(b.name)
		api.approve_boq(b.name)
		self.assertEqual(frappe.db.get_value("BOQ", a.name, "status"), "Approved")
		self.assertEqual(frappe.db.get_value("BOQ", b.name, "status"), "Approved")

	def test_create_revision_of_estimate_numbers_within_its_lineage(self):
		# A revision of a project-less estimate increments within its own base_revision lineage,
		# independent of unrelated estimates (which would collide if numbered by a blank project).
		frappe.get_doc(
			{"doctype": "BOQ", "title": "Unrelated estimate", "revision": 7, "status": "Draft"}
		).insert(ignore_permissions=True)
		base = frappe.get_doc({"doctype": "BOQ", "title": "My estimate", "status": "Draft"}).insert(
			ignore_permissions=True
		)
		rev = frappe.get_doc("BOQ", api.create_revision(base.name))
		self.assertEqual(rev.revision, base.revision + 1)  # 2, not 8
		self.assertEqual(rev.base_revision, base.name)
		self.assertFalse(rev.project)

	# --- estimate -> bid (Quotation / Tender) ---------------------------
	def _approved_estimate(self, with_customer=True):
		"""An Approved, project-less estimate with one group of two priced items."""
		cust = self._make_customer().name if with_customer else None
		b = frappe.get_doc(
			{
				"doctype": "BOQ",
				"customer": cust,
				"title": "Estimate to bid",
				"margin_rate": 12,
				"tax_rate": 18,
			}
		).insert(ignore_permissions=True)
		g = self._group(b.name)
		self._item(b.name, g.name, 10, 100)  # 1000
		self._item(b.name, g.name, 5, 200)  # 1000
		api.submit_boq(b.name)
		api.approve_boq(b.name)
		return b

	def test_create_tender_from_estimate_item_and_group(self):
		from frappe.utils import add_days, today

		b = self._approved_estimate()
		dl = add_days(today(), 30)
		res = api.create_bid_from_boq(b.name, "Tender", "item", submission_deadline=dl)
		self.assertEqual(res["doctype"], "BuildSuite Tenders")
		self.assertEqual(frappe.db.count("BuildSuite Tenders Items", {"parent": res["name"]}), 2)
		# Tender derives the sell value from cost + margin (12%): (1000+1000)*1.12 = 2240 before tax.
		self.assertEqual(frappe.db.get_value("BuildSuite Tenders", res["name"], "bid_before_tax"), 2240)

		grp = api.create_bid_from_boq(b.name, "Tender", "group", submission_deadline=dl)
		self.assertEqual(frappe.db.count("BuildSuite Tenders Items", {"parent": grp["name"]}), 1)
		line = frappe.get_all(
			"BuildSuite Tenders Items", filters={"parent": grp["name"]}, fields=["rate", "unit"]
		)[0]
		self.assertEqual(line.rate, 2000)  # the group's lump sum

	def test_create_quotation_from_estimate(self):
		b = self._approved_estimate()
		res = api.create_bid_from_boq(b.name, "Quotation", "item")
		self.assertEqual(res["doctype"], "Quotation")
		items = frappe.get_all(
			"Quotation Item",
			filters={"parent": res["name"]},
			fields=["source", "price_list_rate", "rate", "qty"],
			order_by="idx asc",
		)
		self.assertEqual(len(items), 2)
		self.assertEqual(items[0].source, "BOQ")
		self.assertEqual(items[0].price_list_rate, 100)  # cost carried as price-list rate
		self.assertEqual(items[0].rate, 112)  # +12% margin derived by ERPNext

	def test_bid_rejects_non_approved_boq(self):
		p = self._make_project(company=self.company)
		b = self._boq(p.name)  # Draft
		with self.assertRaises(frappe.ValidationError):
			api.create_bid_from_boq(b.name, "Tender", "item", submission_deadline="2026-12-31")

	def test_quotation_requires_a_customer(self):
		b = self._approved_estimate(with_customer=False)
		with self.assertRaises(frappe.ValidationError):
			api.create_bid_from_boq(b.name, "Quotation", "item")
		# a Tender does not need one
		from frappe.utils import add_days, today

		res = api.create_bid_from_boq(b.name, "Tender", "item", submission_deadline=add_days(today(), 15))
		self.assertEqual(res["doctype"], "BuildSuite Tenders")

	# --- attach an estimate to a project --------------------------------
	def _project_with_customer(self):
		cust = self._make_customer().name
		p = self._make_project(company=self.company)
		frappe.db.set_value("Project", p.name, "customer", cust)
		return p.name, cust

	def test_attach_estimate_moves_whole_lineage(self):
		project, cust = self._project_with_customer()
		est = frappe.get_doc({"doctype": "BOQ", "title": "Unwon"}).insert(ignore_permissions=True)
		self._item(est.name, self._group(est.name).name, 1, 10)
		rev = api.create_revision(est.name)  # a 2-revision lineage, both project-less
		res = api.attach_estimate_to_project(est.name, project)
		self.assertEqual(res["moved"], 2)
		for name in (est.name, rev):
			self.assertEqual(frappe.db.get_value("BOQ", name, "project"), project)
			self.assertEqual(frappe.db.get_value("BOQ", name, "company"), self.company)
			self.assertEqual(frappe.db.get_value("BOQ", name, "customer"), cust)

	def test_attach_rejects_already_attached(self):
		p = self._make_project(company=self.company)
		b = self._boq(p.name)  # already has a project
		with self.assertRaises(frappe.ValidationError):
			api.attach_estimate_to_project(b.name, p.name)

	def test_attach_rejects_project_with_approved_baseline(self):
		# A project that already carries an approved BOQ can't take another estimate.
		p = self._make_project(company=self.company)
		base = self._boq(p.name)
		api.submit_boq(base.name)
		api.approve_boq(base.name)
		est = frappe.get_doc({"doctype": "BOQ", "title": "Unwon"}).insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			api.attach_estimate_to_project(est.name, p.name)

	# --- actuals --------------------------------------------------------
	def test_recalculate_actuals_from_task(self):
		p = self._make_project(company=self.company)
		t = self._make_task(p.name)
		self._file_tpe(t.name, 40)  # task progress -> 40
		b = self._boq(p.name)
		g = self._group(b.name)
		self._item(b.name, g.name, 10, 100, task=t.name)  # planned 1000
		api.recalculate_actuals(b.name)
		b.reload()
		self.assertEqual(b.actual_amount, 400)  # 10 * 40% * 100

	# --- estimate template import + project/WP clone ---------------------
	def test_import_template_into_boq_creates_lines(self):
		# EST-018 — importing an Estimate Template seeds groups + items onto a
		# Draft BOQ: an Assembly row auto-explodes into sub-items, a Resource
		# row gets a single rate-analysis sub-item.
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		rm = self._rate_master(rate=150)
		asm = frappe.get_doc(
			{
				"doctype": "Assembly",
				"assembly_code": f"TPL-ASM-{frappe.generate_hash(length=5)}",
				"assembly_name": "Tpl Assembly",
				"uom": "Nos",
				"components": [{"resource": rm.name, "coefficient": 2}],
			}
		).insert(ignore_permissions=True)  # rate_per_unit = 300
		tpl = frappe.get_doc(
			{
				"doctype": "Estimate Template",
				"template_code": f"TPL-{frappe.generate_hash(length=5)}",
				"template_name": "Tpl",
				"rows": [
					{
						"group_name": "Civil",
						"line_type": "Assembly",
						"assembly": asm.name,
						"placeholder_qty": 4,
					},
					{
						"group_name": "Civil",
						"line_type": "Resource",
						"resource": rm.name,
						"placeholder_qty": 3,
					},
				],
			}
		).insert(ignore_permissions=True)

		res = api.import_template(b.name, tpl.name)
		self.assertEqual(res["seeded"], 2)
		self.assertEqual(frappe.db.count("BOQ Group", {"boq": b.name}), 1)  # both rows share "Civil"

		items = frappe.get_all(
			"BOQ Item", filters={"boq": b.name}, fields=["name", "assembly", "quantity_source"]
		)
		self.assertEqual(len(items), 2)
		asm_item = next(i for i in items if i.assembly)
		self.assertEqual(asm_item.quantity_source, "Assembly")  # explode_item overwrote "Template"
		self.assertEqual(frappe.db.count("BOQ Sub Item", {"boq_item": asm_item.name}), 1)

		res_item = next(i for i in items if not i.assembly)
		self.assertEqual(res_item.quantity_source, "Template")
		subs = frappe.get_all("BOQ Sub Item", filters={"boq_item": res_item.name}, fields=["rate_master"])
		self.assertEqual(len(subs), 1)
		self.assertEqual(subs[0].rate_master, rm.name)

	def test_import_rows_creates_groups_items_and_units(self):
		# S430 — the parsed-spreadsheet import persists groups + items on a Draft BOQ, creating any
		# missing UOM, auto-coding groups, and reallocating a duplicate item code.
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		payload = {
			"units": ["Running Meter"],  # not in the UOM master -> created
			"groups": [
				{"key": "new:civil", "existingId": None, "code": "", "name": "Civil works"},
				{"key": "new:finishes", "existingId": None, "code": "", "name": "Finishes"},
			],
			"items": [
				{
					"groupKey": "new:civil",
					"code": "1",
					"description": "PCC",
					"unit": "Cubic Meter",
					"plannedQty": 12.5,
					"rate": 5200,
					"costHead": "Material",
				},
				{
					"groupKey": "new:civil",
					"code": "1",
					"description": "RCC (dup code)",
					"unit": "Cubic Meter",
					"plannedQty": 40,
					"rate": 7800,
					"costHead": "Material",
				},
				{
					"groupKey": "new:finishes",
					"code": "",
					"description": "Tile",
					"unit": "Square Meter",
					"plannedQty": 850,
					"rate": 1250,
					"costHead": "",
				},
				{
					"groupKey": "new:finishes",
					"code": "",
					"description": "Custom-unit line",
					"unit": "Running Meter",
					"plannedQty": 10,
					"rate": 100,
					"costHead": "",
				},
			],
		}
		res = api.import_rows(b.name, payload)
		self.assertEqual(res["items"], 4)
		self.assertEqual(res["groups"], 2)
		self.assertTrue(frappe.db.exists("UOM", "Running Meter"))  # created on the user's choice
		self.assertEqual(frappe.db.count("BOQ Group", {"boq": b.name}), 2)
		# The duplicate "1" is reallocated, so all four codes are distinct.
		codes = frappe.get_all("BOQ Item", filters={"boq": b.name}, pluck="code")
		self.assertEqual(len(set(codes)), 4)
		b.reload()
		self.assertEqual(b.planned_amount, 12.5 * 5200 + 40 * 7800 + 850 * 1250 + 10 * 100)

	def test_import_rows_rejects_non_draft(self):
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		api.submit_boq(b.name)
		with self.assertRaises(frappe.ValidationError):
			api.import_rows(b.name, {"groups": [], "items": []})

	def test_clone_estimate_project_to_project(self):
		# EST-019 — cloning to a different project creates a fresh Draft BOQ
		# there; items carry over but with actuals reset (task cleared) and no
		# stale Work Package tag (the target project's WPs don't apply there).
		pa = self._make_project(company=self.company)
		pb = self._other_project()
		b = self._boq(pa.name)
		g = self._group(b.name)
		t = self._make_task(pa.name)
		wp = self._work_package(pa.name)
		self._item(b.name, g.name, 5, 100, task=t.name, work_package=wp.name)

		res = api.clone_boq(from_project=pa.name, to_project=pb.name)
		self.assertEqual(res["mode"], "project-to-project")
		new_boq = res["boq"]
		self.assertNotEqual(new_boq, b.name)
		self.assertEqual(frappe.db.get_value("BOQ", new_boq, "status"), "Draft")

		new_items = frappe.get_all(
			"BOQ Item",
			filters={"boq": new_boq},
			fields=["name", "task", "work_package", "planned_qty", "rate"],
		)
		self.assertEqual(len(new_items), 1)
		ni = new_items[0]
		self.assertIsNone(ni.task)
		self.assertIsNone(ni.work_package)
		self.assertEqual(ni.planned_qty, 5)
		self.assertEqual(ni.rate, 100)

	def test_clone_estimate_wp_to_wp(self):
		# EST-020 — cloning WP->WP within the same project retags a copy of
		# the source WP's lines onto the target WP, inside the SAME BOQ; the
		# original WP's lines are left untouched.
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		g = self._group(b.name)
		wp_a = self._work_package(p.name, name="WPA")
		wp_b = self._work_package(p.name, name="WPB")
		self._item(b.name, g.name, 2, 50, work_package=wp_a.name)

		res = api.clone_boq(
			from_project=p.name, to_project=p.name, from_work_package=wp_a.name, to_work_package=wp_b.name
		)
		self.assertEqual(res["mode"], "wp-to-wp")
		self.assertEqual(res["boq"], b.name)
		self.assertEqual(res["cloned"], 1)
		self.assertEqual(frappe.db.count("BOQ Item", {"boq": b.name, "work_package": wp_a.name}), 1)
		self.assertEqual(frappe.db.count("BOQ Item", {"boq": b.name, "work_package": wp_b.name}), 1)

	def test_clone_wp_to_wp_requires_a_draft_boq(self):
		# A within-project clone adds lines to the source BOQ itself, so it must be editable.
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		g = self._group(b.name)
		wp_a = self._work_package(p.name, name="WPA")
		wp_b = self._work_package(p.name, name="WPB")
		self._item(b.name, g.name, 2, 50, work_package=wp_a.name)
		api.submit_boq(b.name)
		with self.assertRaises(frappe.ValidationError):
			api.clone_boq(
				from_project=p.name, to_project=p.name, from_work_package=wp_a.name, to_work_package=wp_b.name
			)
		self.assertEqual(frappe.db.count("BOQ Item", {"boq": b.name}), 1)

	# --- snapshot vs. re-explode, multi-UOM, manual lines -----------------
	def test_boq_snapshot_immune_to_later_rate_change(self):
		# EST-011 — a BOQ Sub Item's rate is fixed at the moment it's saved from
		# its Rate Master; later changing that resource's rate elsewhere does
		# NOT reach back and alter the already-persisted sub-item.
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		g = self._group(b.name)
		it = self._item(b.name, g.name, 1, 1)
		rm = self._rate_master(rate=500)
		si = frappe.get_doc(
			{
				"doctype": "BOQ Sub Item",
				"boq": b.name,
				"boq_item": it.name,
				"rate_master": rm.name,
				"description": "s",
				"qty_per_unit": 2,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(si.rate, 500)
		self.assertEqual(si.amount, 1000)

		frappe.db.set_value("Construction Rate Master", rm.name, "current_rate", 900)
		si.reload()
		self.assertEqual(si.rate, 500)  # unchanged — no automatic re-snapshot
		self.assertEqual(si.amount, 1000)

	def _linked_sub_item(self, boq, item, rate_master, qty_per_unit=2):
		return frappe.get_doc(
			{
				"doctype": "BOQ Sub Item",
				"boq": boq,
				"boq_item": item,
				"rate_master": rate_master,
				"description": "s",
				"qty_per_unit": qty_per_unit,
			}
		).insert(ignore_permissions=True)

	def test_editing_a_sub_item_keeps_its_snapshot_rate(self):
		# Saving a sub-item again (a new quantity) must not pull the Rate Master's newer rate.
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		it = self._item(b.name, self._group(b.name).name, 1, 1)
		rm = self._rate_master(rate=500)
		si = self._linked_sub_item(b.name, it.name, rm.name)
		frappe.db.set_value("Construction Rate Master", rm.name, "current_rate", 900)

		si.reload()
		si.qty_per_unit = 3
		si.save(ignore_permissions=True)
		self.assertEqual(si.rate, 500)
		self.assertEqual(si.amount, 1500)

	def test_a_new_sub_item_rolls_its_item_up_once(self):
		from unittest.mock import patch

		from buildsuite_core.buildsuite_core.doctype.boq_sub_item import boq_sub_item

		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		it = self._item(b.name, self._group(b.name).name, 1, 1)
		with patch.object(boq_sub_item, "roll_up_item_rate", wraps=boq_sub_item.roll_up_item_rate) as roll_up:
			self._linked_sub_item(b.name, it.name, self._rate_master(rate=500).name)
		self.assertEqual(roll_up.call_count, 1)
		self.assertEqual(frappe.db.get_value("BOQ Item", it.name, "rate"), 1000)

	def test_relinking_a_sub_item_takes_the_new_masters_rate(self):
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		it = self._item(b.name, self._group(b.name).name, 1, 1)
		si = self._linked_sub_item(b.name, it.name, self._rate_master(rate=500).name)
		si.rate_master = self._rate_master(rate=40).name
		si.save(ignore_permissions=True)
		self.assertEqual(si.rate, 40)

	def test_revision_keeps_its_sources_snapshot_rates(self):
		# A revision copies the source's priced lines as they are; today's Rate Master rates are
		# taken only through "Refresh rates".
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		it = self._item(b.name, self._group(b.name).name, 1, 1)
		rm = self._rate_master(rate=500)
		self._linked_sub_item(b.name, it.name, rm.name)
		frappe.db.set_value("Construction Rate Master", rm.name, "current_rate", 900)

		new = api.create_revision(b.name)
		subs = frappe.get_all("BOQ Sub Item", filters={"boq": new}, fields=["rate", "uom"])
		self.assertEqual([(s.rate, s.uom) for s in subs], [(500, "Nos")])
		self.assertEqual(frappe.db.get_value("BOQ", new, "planned_amount"), 1000)

	def test_refresh_rates_takes_the_current_master_rates(self):
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		it = self._item(b.name, self._group(b.name).name, 2, 0)
		rm = self._rate_master(rate=500)
		self._linked_sub_item(b.name, it.name, rm.name)  # item rate = 2 * 500
		self.assertEqual(frappe.db.get_value("BOQ Item", it.name, "rate"), 1000)
		frappe.db.set_value("Construction Rate Master", rm.name, "current_rate", 900)

		self.assertEqual(api.refresh_rates(b.name), {"updated": 1})
		self.assertEqual(frappe.db.get_value("BOQ Sub Item", {"boq_item": it.name}, "rate"), 900)
		self.assertEqual(frappe.db.get_value("BOQ Item", it.name, "rate"), 1800)
		self.assertEqual(frappe.db.get_value("BOQ", b.name, "planned_amount"), 3600)
		self.assertEqual(api.refresh_rates(b.name), {"updated": 0})  # nothing left to change

	def test_refresh_rates_requires_a_draft_boq(self):
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		api.submit_boq(b.name)
		with self.assertRaises(frappe.ValidationError):
			api.refresh_rates(b.name)

	def test_reexplode_refreshes_subitems_to_current_rates(self):
		# EST-012 — re-exploding a line after its Assembly definition changed
		# refreshes the sub-items to match the CURRENT assembly, not the stale one.
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		g = self._group(b.name)
		rm = self._rate_master(rate=100)
		asm = frappe.get_doc(
			{
				"doctype": "Assembly",
				"assembly_code": f"REX-{frappe.generate_hash(length=4)}",
				"assembly_name": "Rex",
				"uom": "Nos",
				"components": [{"resource": rm.name, "coefficient": 2}],
			}
		).insert(ignore_permissions=True)  # rate_per_unit = 200
		it = self._item(b.name, g.name, 1, 0, assembly=asm.name, driving_qty=1)
		api.explode_item(it.name)
		self.assertEqual(frappe.db.count("BOQ Sub Item", {"boq_item": it.name}), 1)

		# Assembly definition changes: a second component is added.
		rm2 = self._rate_master(rate=50)
		asm.append("components", {"resource": rm2.name, "coefficient": 3})
		asm.save(ignore_permissions=True)  # rate_per_unit = 200 + 150 = 350

		api.explode_item(it.name)  # re-explode
		it.reload()
		self.assertEqual(it.rate, 350)
		self.assertEqual(frappe.db.count("BOQ Sub Item", {"boq_item": it.name}), 2)

	def test_multi_uom_component_math(self):
		# EST-013 — an Assembly can mix components across different UOMs (Nos and
		# Kg); each explodes and rolls up on its own numbers, independent of the
		# others' unit.
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		g = self._group(b.name)
		r_nos = self._rate_master(rate=100)  # uom=Nos
		r_kg = frappe.get_doc(
			{
				"doctype": "Construction Rate Master",
				"rate_code": f"KG-{frappe.generate_hash(length=5)}",
				"rate_name": "Kg resource",
				"category": "Material",
				"uom": "Kg",
				"current_rate": 40,
			}
		).insert(ignore_permissions=True)
		asm = frappe.get_doc(
			{
				"doctype": "Assembly",
				"assembly_code": f"MU-{frappe.generate_hash(length=4)}",
				"assembly_name": "Multi UOM",
				"uom": "Nos",
				"components": [
					{"resource": r_nos.name, "coefficient": 2},  # 200
					{"resource": r_kg.name, "coefficient": 5},  # 200
				],
			}
		).insert(ignore_permissions=True)  # rate_per_unit = 400

		it = self._item(b.name, g.name, 1, 0, assembly=asm.name, driving_qty=1)
		api.explode_item(it.name)
		subs = frappe.get_all("BOQ Sub Item", filters={"boq_item": it.name}, fields=["rate_master", "amount"])
		self.assertEqual(len(subs), 2)
		by_resource = {s.rate_master: s for s in subs}
		self.assertEqual(by_resource[r_nos.name].amount, 200)
		self.assertEqual(by_resource[r_kg.name].amount, 200)
		it.reload()
		self.assertEqual(it.rate, 400)

	def test_manual_boq_line_not_overwritten_by_assembly_logic(self):
		# EST-014 — a line with no Assembly link stays quantity_source=Manual
		# and gets no sub-items auto-created.
		p = self._make_project(company=self.company)
		b = self._boq(p.name)
		g = self._group(b.name)
		it = self._item(b.name, g.name, 5, 100)  # no assembly
		self.assertEqual(it.quantity_source, "Manual")
		self.assertEqual(frappe.db.count("BOQ Sub Item", {"boq_item": it.name}), 0)

	# --- BOQ-level defaults + per-WP summary ------------------------------
	def test_boq_tax_and_margin_defaults_applied(self):
		# EST-029 — a new BOQ defaults margin_rate to 10% and tax_rate to 18%
		# when they aren't explicitly set.
		p = self._make_project(company=self.company)
		b = frappe.get_doc({"doctype": "BOQ", "project": p.name, "title": "Defaults"}).insert(
			ignore_permissions=True
		)
		self.assertEqual(b.margin_rate, 10)
		self.assertEqual(b.tax_rate, 18)

	def test_boq_wp_summary_recomputes(self):
		# EST-032 — wp_summaries splits margin/tax/total proportionally across
		# each Work Package's planned share, and recomputes when a line changes.
		p = self._make_project(company=self.company)
		b = self._boq(p.name)  # margin 10%, tax 18%
		g = self._group(b.name)
		wp_a = self._work_package(p.name, name="WPA")
		wp_b = self._work_package(p.name, name="WPB")
		it_a = self._item(b.name, g.name, 10, 100, work_package=wp_a.name)  # 1000
		self._item(b.name, g.name, 10, 100, work_package=wp_b.name)  # 1000
		b.reload()
		by_wp = {r.work_package: r for r in b.wp_summaries}
		self.assertEqual(by_wp[wp_a.name].planned_amount, 1000)
		self.assertEqual(by_wp[wp_b.name].planned_amount, 1000)
		self.assertAlmostEqual(by_wp[wp_a.name].total, 1298, places=2)  # half of 2596
		self.assertAlmostEqual(by_wp[wp_b.name].total, 1298, places=2)

		# Edit one line's rate -> the WP split recomputes to the new proportions.
		it_a.reload()
		it_a.rate = 300  # WPA planned -> 3000
		it_a.save(ignore_permissions=True)
		b.reload()
		by_wp = {r.work_package: r for r in b.wp_summaries}
		self.assertEqual(by_wp[wp_a.name].planned_amount, 3000)
		self.assertEqual(by_wp[wp_b.name].planned_amount, 1000)


class TestDirectorReadsBoqLines(BuildSuiteTestCase):
	"""The Director reads a BOQ's lines but does not change them; the estimation roles still do."""

	LINES = ("BOQ Group", "BOQ Item", "BOQ Sub Item")
	_boq = TestBOQ._boq
	_group = TestBOQ._group
	_item = TestBOQ._item

	def setUp(self):
		super().setUp()
		from buildsuite_core.permissions.setup import setup_boq_permissions

		setup_boq_permissions()
		frappe.clear_cache()

	def _as(self, persona):
		email = f"boq-{persona[:3].lower()}-{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "BOQ",
				"send_welcome_email": 0,
				"user_type": "System User",
				"persona": persona,
				"company": self.company,
			}
		).insert(ignore_permissions=True)
		frappe.set_user(email)
		self.addCleanup(frappe.set_user, "Administrator")
		return email

	def _draft_boq(self):
		p = self._make_project(company=self.company)
		boq = self._boq(p.name)
		self._item(boq.name, self._group(boq.name).name, 2, 50)
		return boq

	def test_the_director_reads_the_lines_and_keeps_the_boq(self):
		self._as("Director / Owner")
		for dt in self.LINES:
			with self.subTest(doctype=dt):
				self.assertTrue(frappe.has_permission(dt, "read"))
				for ptype in ("write", "create", "delete"):
					self.assertFalse(frappe.has_permission(dt, ptype), f"{dt} {ptype}")
		self.assertTrue(frappe.has_permission("BOQ", "write"))
		self.assertTrue(frappe.has_permission("BOQ", "create"))

	def test_the_estimator_still_edits_the_lines(self):
		self._as("Estimator")
		for dt in self.LINES:
			for ptype in ("read", "write", "create", "delete"):
				self.assertTrue(frappe.has_permission(dt, ptype), f"{dt} {ptype}")

	def test_the_boq_api_refuses_the_director_line_changes(self):
		boq = self._draft_boq()
		self._as("Director / Owner")
		with self.assertRaises(frappe.PermissionError):
			api.refresh_rates(boq.name)
		with self.assertRaises(frappe.PermissionError):
			api.import_rows(boq.name, {"groups": []})
		with self.assertRaises(frappe.PermissionError):
			api.create_revision(boq.name)

	def test_the_app_gate_follows_the_line_rule(self):
		from buildsuite_core.api.permission import get_resource_permissions

		self._as("Director / Owner")
		caps = get_resource_permissions()
		self.assertTrue(caps["boqItem"]["r"])
		self.assertEqual(caps["boqItem"]["writeScope"], "none")
		self.assertNotEqual(caps["boq"]["writeScope"], "none")

	def test_the_patch_turns_off_only_the_directors_line_edits(self):
		from buildsuite_core.patches import director_reads_boq_lines

		director = {"parent": "BOQ Item", "role": "BuildSuite Director", "permlevel": 0}
		name = frappe.db.get_value("Custom DocPerm", director, "name")
		frappe.db.set_value("Custom DocPerm", name, {"write": 1, "create": 1, "delete": 1})
		director_r_boq = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": "BOQ", "role": "BuildSuite Director", "permlevel": 0},
			["write", "create"],
			as_dict=True,
		)
		director_reads_boq_lines.execute()
		row = frappe.db.get_value("Custom DocPerm", name, ["read", "write", "create", "delete"], as_dict=True)
		self.assertEqual((row.read, row.write, row.create, row.delete), (1, 0, 0, 0))
		after = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": "BOQ", "role": "BuildSuite Director", "permlevel": 0},
			["write", "create"],
			as_dict=True,
		)
		self.assertEqual(after, director_r_boq, "the Director's BOQ rule is untouched")
		est = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": "BOQ Item", "role": "BuildSuite Estimator", "permlevel": 0},
			["write", "create", "delete"],
			as_dict=True,
		)
		self.assertEqual((est.write, est.create, est.delete), (1, 1, 1))

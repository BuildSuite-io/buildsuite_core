# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The BOQ's extension points for apps built on Core (docs/extension-sdk-guide.md, "Backend
hooks"). Each one keeps Core's behaviour when nothing is configured; these tests cover both the
default and the extension."""

from contextlib import contextmanager
from unittest.mock import patch

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from buildsuite_core.api import boq as api
from buildsuite_core.tests.base import BuildSuiteTestCase

# Custom fields the tests add to the four BOQ doctypes: one copied, one marked No Copy.
CUSTOM = {
	dt: [
		{"fieldname": "bsx_note", "fieldtype": "Data", "label": "BSX Note"},
		{"fieldname": "bsx_private", "fieldtype": "Data", "label": "BSX Private", "no_copy": 1},
	]
	for dt in ("BOQ", "BOQ Group", "BOQ Item", "BOQ Sub Item")
}

# Functions the tests register under a hook record their calls here.
CALLS = []


def record_revision(src, new):
	CALLS.append(("revision", src, new))


@contextmanager
def hooked(**hooks):
	"""Run with extra functions listed under the given hook names (as an app's hooks.py would)."""
	original = frappe.get_hooks

	def get_hooks(hook=None, *args, **kwargs):
		if hook in hooks:
			return list(hooks[hook])
		return original(hook, *args, **kwargs)

	with patch.object(frappe, "get_hooks", get_hooks):
		yield


class _BOQBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		CALLS.clear()
		self.project = self._make_project(company=self.company).name

	def _other_project(self):
		h = frappe.generate_hash(length=6)
		return (
			frappe.get_doc(
				{
					"doctype": "Project",
					"project_name": f"UAT {h}",
					"custom_project_id": f"UAT-{h}",
					"project_status": "Ongoing",
					"company": self.company,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _boq(self, **kw):
		return frappe.get_doc(
			{
				"doctype": "BOQ",
				"project": self.project,
				"title": "Ext",
				"margin_rate": 10,
				"tax_rate": 18,
				**kw,
			}
		).insert(ignore_permissions=True)

	def _group(self, boq, **kw):
		return frappe.get_doc(
			{"doctype": "BOQ Group", "boq": boq, "code": "A", "group_name": "Civil", **kw}
		).insert(ignore_permissions=True)

	def _item(self, boq, group, qty=1, rate=0, **kw):
		return frappe.get_doc(
			{
				"doctype": "BOQ Item",
				"boq": boq,
				"boq_group": group,
				"code": f"A.{frappe.generate_hash(length=3)}",
				"description": "x",
				"unit": "Nos",
				"planned_qty": qty,
				"rate": rate,
				**kw,
			}
		).insert(ignore_permissions=True)

	def _sub_item(self, boq, item, rate_master, qty_per_unit=2, **kw):
		return frappe.get_doc(
			{
				"doctype": "BOQ Sub Item",
				"boq": boq,
				"boq_item": item,
				"rate_master": rate_master,
				"description": "s",
				"qty_per_unit": qty_per_unit,
				**kw,
			}
		).insert(ignore_permissions=True)


class TestRevisionCopiesCustomFields(_BOQBase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		create_custom_fields(CUSTOM)
		frappe.db.commit()  # the schema change commits anyway; make the fixture explicit

	@classmethod
	def tearDownClass(cls):
		for dt, fields in CUSTOM.items():
			for f in fields:
				frappe.delete_doc("Custom Field", f"{dt}-{f['fieldname']}", force=True)
			frappe.clear_cache(doctype=dt)
		frappe.db.commit()  # the fixtures' schema change must not leak into other tests
		super().tearDownClass()

	def _tree(self):
		b = self._boq(bsx_note="head", bsx_private="head-private")
		g = self._group(b.name, bsx_note="group", bsx_private="x")
		it = self._item(b.name, g.name, 2, bsx_note="item", bsx_private="x")
		rm = self._make_rate_master(rate=50)
		self._sub_item(b.name, it.name, rm.name, bsx_note="sub", bsx_private="x")
		return b

	def test_a_revision_copies_custom_fields_but_not_no_copy_ones(self):
		b = self._tree()
		new = api.create_revision(b.name)
		self.assertEqual(frappe.db.get_value("BOQ", new, ["bsx_note", "bsx_private"]), ("head", None))
		for dt, note in (("BOQ Group", "group"), ("BOQ Item", "item"), ("BOQ Sub Item", "sub")):
			with self.subTest(doctype=dt):
				rows = frappe.get_all(dt, filters={"boq": new}, fields=["bsx_note", "bsx_private"])
				self.assertEqual(len(rows), 1)
				self.assertEqual((rows[0].bsx_note, rows[0].bsx_private), (note, None))

	def test_a_revision_still_resets_lineage_status_and_totals(self):
		b = self._tree()
		api.submit_boq(b.name)
		api.approve_boq(b.name)
		new = frappe.get_doc("BOQ", api.create_revision(b.name))
		self.assertEqual((new.status, new.base_revision, new.revision), ("Draft", b.name, 2))
		self.assertFalse(new.approved_by)
		self.assertEqual(new.margin_rate, 10)
		self.assertEqual(new.planned_amount, 200)  # 2 x (2 x 50), recomputed from the copied tree

	def test_a_project_clone_copies_custom_fields(self):
		self._tree()
		other = self._other_project()
		res = api.clone_boq(from_project=self.project, to_project=other)
		self.assertEqual(frappe.db.get_value("BOQ Item", {"boq": res["boq"]}, "bsx_note"), "item")


class TestRevisionCreatedHook(_BOQBase):
	def test_hook_gets_the_source_and_the_new_revision(self):
		b = self._boq()
		with hooked(buildsuite_boq_revision_created=[f"{__name__}.record_revision"]):
			new = api.create_revision(b.name)
		self.assertEqual(CALLS, [("revision", b.name, new)])

	def test_no_hook_no_call(self):
		api.create_revision(self._boq().name)
		self.assertEqual(CALLS, [])


class TestPublicPermissionHelpers(_BOQBase):
	def test_public_names_and_old_aliases(self):
		self.assertIs(api._require_write, api.require_boq_write)
		self.assertIs(api._require_draft, api.require_boq_draft)

	def test_require_boq_draft_refuses_a_submitted_boq(self):
		b = self._boq()
		api.require_boq_draft(b)  # a Draft passes
		api.submit_boq(b.name)
		b.reload()
		with self.assertRaises(frappe.ValidationError):
			api.require_boq_draft(b)

	def test_require_boq_write_refuses_a_user_without_write(self):
		b = self._boq()
		api.require_boq_write(b.name)  # Administrator passes
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				api.require_boq_write(b.name)
		finally:
			frappe.set_user("Administrator")


class TestRateOverride(_BOQBase):
	def test_default_takes_the_rate_master_rate(self):
		b = self._boq()
		it = self._item(b.name, self._group(b.name).name)
		si = self._sub_item(b.name, it.name, self._make_rate_master(rate=80).name, rate=999)
		self.assertEqual(si.rate, 80)

	def test_an_overridden_rate_is_kept_and_survives_refresh(self):
		b = self._boq()
		it = self._item(b.name, self._group(b.name).name)
		rm = self._make_rate_master(rate=80)
		si = self._sub_item(b.name, it.name, rm.name, rate=95, rate_overridden=1)
		self.assertEqual((si.rate, si.uom), (95, "Nos"))
		frappe.db.set_value("Construction Rate Master", rm.name, "current_rate", 120)
		api.refresh_rates(b.name)
		self.assertEqual(frappe.db.get_value("BOQ Sub Item", si.name, "rate"), 95)

	def test_clearing_the_override_takes_the_master_rate_again(self):
		b = self._boq()
		it = self._item(b.name, self._group(b.name).name)
		si = self._sub_item(b.name, it.name, self._make_rate_master(rate=80).name, rate=95, rate_overridden=1)
		si.rate_overridden = 0
		si.save(ignore_permissions=True)
		self.assertEqual(si.rate, 80)

	def test_snapshot_method_is_the_override_point(self):
		from buildsuite_core.buildsuite_core.doctype.boq_sub_item.boq_sub_item import BOQSubItem

		def from_elsewhere(doc):
			doc.rate = 7

		b = self._boq()
		it = self._item(b.name, self._group(b.name).name)
		with patch.object(BOQSubItem, "_snapshot_rate_master", from_elsewhere):
			si = self._sub_item(b.name, it.name, self._make_rate_master(rate=80).name)
		self.assertEqual(si.rate, 7)


def margin_tax_flat(value, doc, planned):
	return (500, 0)


def contract_twenty_percent(value, doc):
	value.margin_percent = 20
	value.contract_value = 5000
	return value


class TestContractValue(_BOQBase):
	def _priced(self, **kw):
		b = self._boq(**kw)
		g = self._group(b.name)
		self._item(b.name, g.name, 10, 100)
		self._item(b.name, g.name, 5, 200)
		b.reload()
		return b

	def test_default_matches_the_boq_figures(self):
		from buildsuite_core.sdk import get_boq_contract_value

		value = get_boq_contract_value(self._priced().name)
		self.assertEqual(value.planned_amount, 2000)
		self.assertEqual((value.margin_percent, value.tax_percent), (10, 18))
		self.assertEqual(value.contract_value, 2200)  # planned + margin, before tax

	def test_margin_tax_hook_replaces_the_maths_and_keeps_the_wp_split(self):
		with hooked(buildsuite_boq_margin_tax=[f"{__name__}.margin_tax_flat"]):
			b = self._priced()
			b.save(ignore_permissions=True)
		self.assertEqual((b.margin_amount, b.tax_amount, b.total), (500, 0, 2500))
		self.assertAlmostEqual(sum(r.margin_amount for r in b.wp_summaries), 500)

	def _approved_estimate(self):
		b = frappe.get_doc({"doctype": "BOQ", "title": "Estimate", "margin_rate": 12, "tax_rate": 18}).insert(
			ignore_permissions=True
		)
		g = self._group(b.name)
		self._item(b.name, g.name, 10, 100)
		self._item(b.name, g.name, 5, 200)
		api.submit_boq(b.name)
		api.approve_boq(b.name)
		return b

	def test_contract_hook_reaches_bids(self):
		from frappe.utils import add_days, today

		b = self._approved_estimate()
		with hooked(buildsuite_boq_contract_value=[f"{__name__}.contract_twenty_percent"]):
			bid = api.create_bid_from_boq(b.name, "Tender", "item", submission_deadline=add_days(today(), 30))
		# 2000 cost at the hook's 20% margin, not the BOQ's 12%.
		self.assertEqual(frappe.db.get_value("BuildSuite Tenders", bid["name"], "bid_before_tax"), 2400)

	def test_contract_hook_reaches_a_project_raised_without_an_offer(self):
		# (With a won or pending offer, the offer's value is the contract value, as before.)
		b = self._approved_estimate()
		with hooked(buildsuite_boq_contract_value=[f"{__name__}.contract_twenty_percent"]):
			project = api.create_project_from_boq(b.name, name=f"Ext {frappe.generate_hash(length=6)}")
		self.assertEqual(frappe.db.get_value("Project", project["project"], "contract_value"), 5000)


class TestWorkflowSettings(_BOQBase):
	def _set(self, fieldname, value):
		frappe.db.set_single_value("Project Settings", fieldname, value)

	def test_defaults_keep_todays_rules(self):
		self._set("boq_require_submit_before_approve", 0)
		self._set("boq_disable_explode", 0)
		self.assertEqual(api.get_boq_rules(), {"explode": True, "approve_needs_submit": False})
		b = self._boq()
		self.assertEqual(api.approve_boq(b.name), "Approved")  # a Draft approves directly

	def test_approval_can_require_submission(self):
		self._set("boq_require_submit_before_approve", 1)
		b = self._boq()
		with self.assertRaises(frappe.ValidationError):
			api.approve_boq(b.name)
		api.submit_boq(b.name)
		self.assertEqual(api.approve_boq(b.name), "Approved")

	def test_explosion_can_be_turned_off(self):
		self._set("boq_disable_explode", 1)
		self.assertFalse(api.get_boq_rules()["explode"])
		rm = self._make_rate_master(rate=10)
		asm = frappe.get_doc(
			{
				"doctype": "Assembly",
				"assembly_code": f"BSX-{frappe.generate_hash(length=4)}",
				"assembly_name": "A",
				"uom": "Nos",
				"components": [{"resource": rm.name, "coefficient": 2}],
			}
		).insert(ignore_permissions=True)
		b = self._boq()
		it = self._item(b.name, self._group(b.name).name, 1, 0, assembly=asm.name)
		with self.assertRaises(frappe.ValidationError):
			api.explode_item(it.name)
		self.assertEqual(frappe.db.count("BOQ Sub Item", {"boq_item": it.name}), 0)


def record_roll_up(item_name):
	CALLS.append(("rolled_up", item_name, frappe.db.get_value("BOQ Item", item_name, "rate")))


class TestItemRolledUpHook(_BOQBase):
	def test_hook_runs_after_the_item_is_updated(self):
		b = self._boq()
		it = self._item(b.name, self._group(b.name).name)
		with hooked(buildsuite_boq_item_rolled_up=[f"{__name__}.record_roll_up"]):
			self._sub_item(b.name, it.name, self._make_rate_master(rate=30).name)  # 2 x 30
		self.assertEqual(CALLS, [("rolled_up", it.name, 60)])

	def test_no_hook_no_call(self):
		b = self._boq()
		it = self._item(b.name, self._group(b.name).name)
		self._sub_item(b.name, it.name, self._make_rate_master(rate=30).name)
		self.assertEqual(CALLS, [])


class TestPersonaHomeKind(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		frappe.local.request_cache.clear()  # home_kind is cached per request

	def _persona(self, slug, kind=None):
		return frappe.get_doc(
			{
				"doctype": "Persona",
				"persona_name": f"BSX {slug}",
				"slug": slug,
				"home_kind": kind,
				"project_visibility": "Team projects only",
			}
		).insert(ignore_permissions=True)

	def test_built_in_defaults_hold_with_the_field_blank(self):
		from buildsuite_core.utils.persona import DEFAULT_HOME_KIND, home_kind

		for slug in DEFAULT_HOME_KIND:
			frappe.db.set_value("Persona", {"slug": slug}, "home_kind", None)
		frappe.local.request_cache.clear()
		for slug, kind in DEFAULT_HOME_KIND.items():
			with self.subTest(slug=slug):
				self.assertEqual(home_kind(slug), kind)
		self.assertIsNone(home_kind("accountant"))  # by name only, as before

	def test_a_custom_persona_takes_its_kind_from_the_record(self):
		from buildsuite_core.api import my_work

		self._persona("bsx-contracts", "Office")
		self.assertTrue(my_work._is("bsx-contracts", "Office", "Owner"))
		self.assertFalse(my_work._is("bsx-contracts", "Owner"))

	def test_a_site_can_change_a_built_in_personas_kind(self):
		from buildsuite_core.api import my_work

		frappe.db.set_value("Persona", {"slug": "qs"}, "home_kind", "Site")
		frappe.local.request_cache.clear()
		self.assertTrue(my_work._is("qs", "Site"))

	def test_the_patch_fills_only_empty_kinds(self):
		from buildsuite_core.patches import set_persona_home_kind

		frappe.db.set_value("Persona", {"slug": "pm"}, "home_kind", None)
		frappe.db.set_value("Persona", {"slug": "qs"}, "home_kind", "Site")
		set_persona_home_kind.execute()
		self.assertEqual(frappe.db.get_value("Persona", {"slug": "pm"}, "home_kind"), "Office")
		self.assertEqual(frappe.db.get_value("Persona", {"slug": "qs"}, "home_kind"), "Site")

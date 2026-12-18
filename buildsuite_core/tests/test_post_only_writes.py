# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Whitelisted endpoints that change data accept POST only.

Frappe commits the database only for POST, PUT, PATCH and DELETE: after a GET it rolls back. So a
write endpoint called with GET reports success and saves nothing, which is easy to hit from any
client (the Flutter app, a script). Every BuildSuite whitelisted function whose name says it
writes (save_, submit_, cancel_, create_, ...) must be POST-only; the Marketplace audit's
whitelisted-side-effect-on-get rule asks the same."""

import importlib
import pkgutil
import re

import frappe

import buildsuite_core
from buildsuite_core.tests.base import BuildSuiteTestCase

WRITE_NAME = re.compile(
	r"^(save|submit|cancel|amend|delete|remove|set|create|update|confirm|capture|approve|reject|"
	r"send|mark|disburse|add|record|apply|revert|close|reopen|restore|import|upload|rename|assign|"
	r"seed|sync|generate|make|convert|accept|decide|post|reset|toggle|move|duplicate|copy|link|"
	r"unlink|enable|disable|archive|clear|explode|recalculate|recompute|clone|refresh|revise)"
)
# Named like a write, but only reads.
READS = {"disbursement_prefill"}


def _import_all():
	for mod in pkgutil.walk_packages(buildsuite_core.__path__, "buildsuite_core."):
		if ".tests" in mod.name or ".patches" in mod.name or mod.name.endswith(".hooks"):
			continue
		try:
			importlib.import_module(mod.name)
		except Exception:  # a module that needs an optional app; not an endpoint we serve
			continue


class TestPostOnlyWrites(BuildSuiteTestCase):
	def test_every_write_endpoint_is_post_only(self):
		_import_all()
		allowed = frappe.allowed_http_methods_for_whitelisted_func
		offenders = []
		for fn in frappe.whitelisted:
			module = getattr(fn, "__module__", "") or ""
			name = getattr(fn, "__name__", "")
			if not module.startswith("buildsuite_core.") or name in READS or not WRITE_NAME.match(name):
				continue
			if list(allowed.get(fn, ["GET", "POST", "PUT", "DELETE"])) != ["POST"]:
				offenders.append(f"{module}.{name}")
		self.assertEqual(offenders, [], "write endpoints still accepting GET")

	def test_known_field_writes_refuse_get(self):
		"""The writes the BuildSuite Field app and the mobile app call."""
		from buildsuite_core.api import expense_entry, field_deliveries, petty_cash, procurement_docs, todo

		allowed = frappe.allowed_http_methods_for_whitelisted_func
		for fn in (
			field_deliveries.confirm_delivery,
			field_deliveries.capture_unmatched_delivery,
			procurement_docs.save_material_request,
			procurement_docs.submit_purchase_receipt,
			petty_cash.save_request,
			petty_cash.cancel_request,
			expense_entry.save_expense,
			expense_entry.submit_expense,
			expense_entry.cancel_expense,
			todo.set_todo_status,
		):
			self.assertEqual(list(allowed[fn]), ["POST"], fn.__name__)

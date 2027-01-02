# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Permission-matrix tests — persona role sync (what happens when a user's persona
changes) and per-persona report access, encoded from the Dashboard/Report access
sheets.

Two dimensions are covered here:

* **Persona role sync** (``TestPersonaRoleSync``) — creating a user with a persona,
  and *switching* a user's persona, must leave exactly the right BuildSuite roles.
  This is where the reported "System Manager carried over after switching persona"
  bug lives.

* **Report access** (``TestReportAccessMatrix``) — the six role-gated Script Reports
  must be runnable by exactly the personas the access sheet says, and no others.

Dashboard / workspace visibility is intentionally NOT tested here: it is enforced
entirely client-side (``frontend/src/data/roles.js`` ``WORKSPACE_VISIBILITY``), so
there is nothing on the Python backend to assert. See the module docstring note.
"""

import frappe

from buildsuite_core.api.permission import _CAP_PTYPES, get_resource_permissions
from buildsuite_core.permissions.procurement_status import writes_only_as_director
from buildsuite_core.permissions.resource_map import RESOURCE_DOCTYPES
from buildsuite_core.permissions.setup import STATUS_STEP_DOCTYPES, WORKFLOW_EDITOR_ROLE
from buildsuite_core.tests.base import BuildSuiteTestCase

# persona record name -> the single BuildSuite/native role it manages.
PERSONA_ROLE = {
	"Director / Owner": "BuildSuite Director",
	"Project Manager": "BuildSuite PM",
	"Estimator": "BuildSuite Estimator",
	"Quantity Surveyor": "BuildSuite QS",
	"Site Engineer": "BuildSuite Site Engineer",
	"Foreman / Supervisor": "BuildSuite Foreman",
	"Procurement Officer": "BuildSuite Procurement Officer",
	"Store Keeper": "BuildSuite Store Keeper",
	"Accountant": "BuildSuite Accountant",
	"HR Manager": "BuildSuite HR Manager",
	"System Manager (Admin)": "System Manager",
	"BuildSuite Administrator": "BuildSuite Administrator",
}
ADMIN_PERSONAS = ("System Manager (Admin)", "BuildSuite Administrator")
FIELD_PERSONAS = [p for p in PERSONA_ROLE if p not in ADMIN_PERSONAS]
MANAGED_ROLES = set(PERSONA_ROLE.values())


class _PersonaBase(BuildSuiteTestCase):
	def _make_user(self, persona):
		email = f"pm-{persona[:4].strip().lower().replace(' ', '')}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Matrix",
				"user_type": "System User",
				"send_welcome_email": 0,
				"persona": persona,
			}
		).insert(ignore_permissions=True)
		return email

	def _switch(self, email, persona):
		u = frappe.get_doc("User", email)
		u.persona = persona
		u.save(ignore_permissions=True)

	def _roles(self, email):
		return {r.role for r in frappe.get_doc("User", email).roles}


class TestPersonaRoleSync(_PersonaBase):
	# --- granting -------------------------------------------------------------
	def test_each_persona_grants_only_its_managed_role(self):
		"""Setting a persona grants that persona's role + the workflow-editor marker,
		and none of the OTHER personas' managed roles."""
		for persona, role in PERSONA_ROLE.items():
			with self.subTest(persona=persona):
				email = self._make_user(persona)
				roles = self._roles(email)
				self.assertIn(role, roles, f"{persona} should grant {role}")
				self.assertIn(WORKFLOW_EDITOR_ROLE, roles, f"{persona} should grant the workflow-editor role")
				stray = (MANAGED_ROLES - {role}) & roles
				self.assertFalse(stray, f"{persona} leaked other personas' roles: {stray}")

	# --- a persona user is a System User (can log in without System Manager) --
	def test_persona_makes_the_user_a_system_user(self):
		"""A persona user works in the Desk/SPA, so setting a persona must make them a System
		User — otherwise login needs a System Manager role added on top, which over-grants (e.g.
		System Manager unlocks the full Project Finance workspace)."""
		email = f"su-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "SysUser",
				"user_type": "Website User",  # deliberately NOT a system user
				"send_welcome_email": 0,
				"persona": "Site Engineer",
			}
		).insert(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("User", email, "user_type"), "System User")

	# --- switching between field personas ------------------------------------
	def test_switch_chain_keeps_only_current_field_persona_role(self):
		"""Switch one user through every ordinary persona in turn. At each step it must
		hold the new persona's role and NONE of the personas seen earlier — the running
		'changes of persona' the report sheet cares about. (One user, to stay under the
		User-creation throttle.)"""
		chain = FIELD_PERSONAS
		email = self._make_user(chain[0])
		seen = {chain[0]}
		for nxt in chain[1:]:
			self._switch(email, nxt)
			seen.add(nxt)
			roles = self._roles(email)
			with self.subTest(step=nxt):
				self.assertIn(PERSONA_ROLE[nxt], roles, f"{nxt} role not granted after switch")
				stale = {PERSONA_ROLE[p] for p in seen if p != nxt} & roles
				self.assertFalse(stale, f"stale role(s) survived after switching to {nxt}: {stale}")

	# --- switching AWAY FROM an admin persona (the reported bug) --------------
	def test_switch_away_from_admin_persona_strips_admin_role(self):
		"""THE REPORTED BUG. A user on an admin persona, moved to an ordinary persona,
		must lose the admin role that only the admin persona granted."""
		for admin in ADMIN_PERSONAS:
			with self.subTest(frm=admin):
				email = self._make_user(admin)
				self.assertIn(PERSONA_ROLE[admin], self._roles(email))
				self._switch(email, "Site Engineer")
				roles = self._roles(email)
				self.assertNotIn(
					PERSONA_ROLE[admin],
					roles,
					f"{PERSONA_ROLE[admin]} (granted only by the {admin} persona) survived the switch to Site Engineer",
				)
				self.assertIn("BuildSuite Site Engineer", roles)

	# --- switching INTO an admin persona -------------------------------------
	def test_switch_into_admin_persona_grants_admin_role(self):
		for admin in ADMIN_PERSONAS:
			with self.subTest(to=admin):
				email = self._make_user("Site Engineer")
				self._switch(email, admin)
				roles = self._roles(email)
				self.assertIn(PERSONA_ROLE[admin], roles)
				self.assertNotIn("BuildSuite Site Engineer", roles, "stale Site Engineer role survived")

	# --- round trip through the admin persona --------------------------------
	def test_round_trip_through_admin_persona(self):
		"""Admin -> field -> admin: the admin role is gone in the middle and back at
		the end (no stale accumulation, correct re-grant)."""
		email = self._make_user("System Manager (Admin)")
		self._switch(email, "Site Engineer")
		self.assertNotIn("System Manager", self._roles(email), "System Manager not dropped mid round-trip")
		self._switch(email, "System Manager (Admin)")
		self.assertIn("System Manager", self._roles(email), "System Manager not re-granted on return")

	# --- manual (non-persona) roles are preserved ----------------------------
	def test_manual_role_survives_persona_switch(self):
		"""A role added on top of a persona (not granted by it) must never be stripped
		by a later persona switch — combined-responsibility users are legitimate."""
		email = self._make_user("Project Manager")
		u = frappe.get_doc("User", email)
		u.append("roles", {"role": "BuildSuite QS"})  # manual add, not from the PM persona
		u.save(ignore_permissions=True)
		self._switch(email, "Estimator")
		roles = self._roles(email)
		self.assertIn("BuildSuite QS", roles, "manually-added role was wrongly stripped on switch")
		self.assertIn("BuildSuite Estimator", roles)
		self.assertNotIn("BuildSuite PM", roles, "stale PM role survived")

	# --- no accumulation across repeated switches ----------------------------
	def test_repeated_switches_do_not_accumulate_roles(self):
		email = self._make_user("Project Manager")
		self._switch(email, "Estimator")
		self._switch(email, "Quantity Surveyor")
		managed = self._roles(email) & MANAGED_ROLES
		self.assertEqual(
			managed,
			{"BuildSuite QS"},
			f"only the final persona's role should remain, found {managed}",
		)


# The six role-gated reports, mirroring the authoritative roles in report_access.py (which were
# re-baselined to the access sheet and are what fresh installs + migrate apply). Each value is the
# personas that report should be runnable by. The other matrix rows are ungated route tiles /
# bespoke Vue views (no Report to gate) and can't be asserted here.
REPORT_MATRIX = {
	"Billing and Collection": {
		"Director / Owner",
		"Project Manager",
		"Accountant",
		"System Manager (Admin)",
		"BuildSuite Administrator",
	},
	"Subcontractor Position": {
		"Director / Owner",
		"Project Manager",
		"Accountant",
		"System Manager (Admin)",
		"BuildSuite Administrator",
	},
	"Material Status": {
		"Director / Owner",
		"Project Manager",
		"Site Engineer",
		"Foreman / Supervisor",
		"System Manager (Admin)",
		"BuildSuite Administrator",
	},
	"Subcontractor Work Order Register": {
		"Director / Owner",
		"Project Manager",
		"Quantity Surveyor",
		"Site Engineer",
		"Procurement Officer",
		"Accountant",
		"System Manager (Admin)",
		"BuildSuite Administrator",
	},
	"Measurement Book Register": {
		"Director / Owner",
		"Project Manager",
		"Quantity Surveyor",
		"Site Engineer",
		"System Manager (Admin)",
		"BuildSuite Administrator",
	},
	"Subcontractor Bill Register": {
		"Director / Owner",
		"Project Manager",
		"Quantity Surveyor",
		"Procurement Officer",
		"Accountant",
		"System Manager (Admin)",
		"BuildSuite Administrator",
	},
	# Procurement > Supplier Quotation Comparison (an anchor for the bespoke Vue report).
	"BuildSuite Supplier Quotation Comparison": {
		"Director / Owner",
		"Procurement Officer",
		"System Manager (Admin)",
		"BuildSuite Administrator",
	},
	# Project Finance > Profit & Loss: not the PM or the QS (2026-12-15).
	"BuildSuite Profit and Loss": {
		"Director / Owner",
		"Accountant",
		"System Manager (Admin)",
		"BuildSuite Administrator",
	},
	# Stock / Procurement > Material at Site: whoever reads the stock balance, the QS included.
	"BuildSuite Material at Site": {
		"Director / Owner",
		"Project Manager",
		"Quantity Surveyor",
		"Site Engineer",
		"Procurement Officer",
		"Store Keeper",
		"Accountant",
		"System Manager (Admin)",
		"BuildSuite Administrator",
	},
}


class TestReportAccessMatrix(_PersonaBase):
	def _can_run(self, email, report):
		"""True if the given user is allowed to run the report (its is_permitted gate)."""
		frappe.set_user(email)
		try:
			return bool(frappe.get_cached_doc("Report", report).is_permitted())
		finally:
			frappe.set_user("Administrator")

	def test_report_access_matches_the_matrix(self):
		"""Each of the six role-gated reports must be runnable by exactly the personas
		the access sheet lists — a persona outside the row must be denied."""
		# One user per persona, reused across reports.
		users = {p: self._make_user(p) for p in PERSONA_ROLE}
		for report, allowed_personas in REPORT_MATRIX.items():
			if not frappe.db.exists("Report", report):
				self.skipTest(f"Report {report!r} not installed on this site")
			for persona, email in users.items():
				expected = persona in allowed_personas
				with self.subTest(report=report, persona=persona):
					self.assertEqual(
						self._can_run(email, report),
						expected,
						f"{persona} {'should' if expected else 'should NOT'} be able to run {report!r}",
					)


# --- Per-persona CRUD matrix -------------------------------------------------
# The permission letters, mapped to the Frappe DocPerm ptypes they represent. "X"
# is cancel+amend (they always move together on a submittable doctype).
_LETTER_PTYPES = {
	"c": ("create",),
	"r": ("read",),
	"w": ("write",),
	"d": ("delete",),
	"s": ("submit",),
	"x": ("cancel", "amend"),
}
# The full ptype universe to check, by submittability: on a submittable doctype we
# assert all of CRWDSX; on a plain master, only CRWD (submit/cancel/amend don't exist).
_SUB_UNIVERSE = "crwdsx"
_NONSUB_UNIVERSE = "crwd"

# Per-persona permission matrices, transcribed from the persona rulings. Each doctype maps
# to the letters the persona SHOULD hold; every OTHER letter in that doctype's universe must
# be DENIED. So both an over-grant (a read-only doctype regaining write) and a lost grant (a
# full doctype losing submit) fail the test. An empty string = NO access (every ptype denied,
# read included) — e.g. the Foreman must not even see Supplier Bill.
#   Submittability caveats: Petty Cash Request and Machinery Usage are plain masters (not
#   submittable), so their "full" is CRWD — a ruling's "S/X" simply don't exist for them.
#   Payment Entry backs the Supplier/Customer "advances" (there is no Advance doctype).
PERSONA_CRUD_MATRIX = {
	"Director / Owner": {
		"Labour Cost Booking": "crwdsx",  # every worker's pay: finance only
		"Client Bill": "crwd",  # claims to the client
		"Request for Quotation": "r",  # read only (ISS-473): Procurement raises and sends them
		"Supplier Quotation": "r",
		"Schedule Snapshot": "rd",  # read + Delete revision; capture/restore need neither (ISS-473)
		"Subcontractor Work Order": "crwdsx",
		"Measurement Book": "r",
		"Subcontractor Bill": "r",
		"Purchase Invoice": "crwdsx",  # Supplier Bill
		"Payment Entry": "r",  # Supplier / Customer advances
		"Sales Invoice": "crwdsx",
		"Employee": "r",  # Field Employee
		"Crew": "r",
		"Field Attendance": "r",
		"Machinery": "r",
		"Machinery Usage": "r",
		"Customer": "crwd",
		"Supplier": "crwd",
		"Expense Entry": "crwdsx",
		"Petty Cash Request": "crwd",
		"Lead": "crwd",  # Sales > Leads — full
	},
	"Foreman / Supervisor": {
		"Labour Cost Booking": "",  # every worker's pay: finance only
		"Request for Quotation": "",  # RFQ / quotations: Director + Procurement only
		"Supplier Quotation": "",
		"Lead": "",  # Sales > Leads — no access
		"Purchase Invoice": "",  # Supplier Bill — no access at all (not even read)
		"Employee": "r",  # Field Employee — read-only
		"Crew": "crw",  # maintain membership; no delete
		"Field Attendance": "crwdsx",  # the muster — full
		"Labour Attendance Register": "r",  # derived register — read-only
		"Overtime Attendance Register": "r",  # derived register — read-only
		"Machinery": "r",
		"Machinery Usage": "crw",  # raises and edits drafts; submitting is the Site Engineer / PM
		"Project": "r",  # must read Project or the project-field selector is empty
		"Purchase Order": "r",  # confirms deliveries against it; never raises or changes one
		"Subcontractor Work Order": "r",  # files the daily headcount against it (own projects only)
	},
	"Project Manager": {
		"Labour Cost Booking": "",  # every worker's pay: finance only
		"Client Bill": "crwd",  # claims to the client
		"Request for Quotation": "",  # RFQ / quotations: Director + Procurement only
		"Supplier Quotation": "",
		"Supplier": "crw",  # Subcontractor — maintain, but no delete
		"Subcontractor Work Order": "crwdsx",  # full — PM owns the commitment doc
		"Subcontractor Bill": "crw",  # prepare bills; QS/Procurement submit, so no D/S/X
		"Purchase Invoice": "crw",  # Supplier Bill — raise + edit; Accountant submits
		"Payment Entry": "r",  # Supplier / Customer advances — read-only
		"Sales Invoice": "r",  # read-only (billing context, not raising)
		"Employee": "crwd",  # Field Employee — full master maintenance
		"Field Attendance": "r",  # reads the muster; the site team and HR keep it
		"Purchase Receipt": "r",  # reads deliveries; the site team and stores record them
		"Timesheet": "crwdsx",  # still enters timesheets
		"Crew": "crwd",  # full
		"Labour Attendance Register": "r",  # derived register — read-only
		"Overtime Attendance Register": "r",  # derived register — read-only
		"Machinery": "crw",  # register — maintain, no delete
		"Machinery Type": "r",  # must read the type master or the selector is empty
		"Customer": "crw",  # maintain, no delete
		"Lead": "r",  # Sales > Leads — read-only (a quotation's lead on their project)
		"Purchase Order": "r",
		"GL Entry": "",  # no General Ledger / profit and loss (2026-12-15)
	},
	"Store Keeper": {
		"Labour Cost Booking": "",  # every worker's pay: finance only
		"Request for Quotation": "",  # RFQ / quotations: Director + Procurement only
		"Supplier Quotation": "",
		"Supplier": "r",  # read-only — Store Keeper reads suppliers in its receipt/custody context
		"Purchase Invoice": "r",  # Supplier Bill — read-only, no create
		"Payment Entry": "",  # advances — no access at all
		"Machinery": "crwd",  # register — full custody maintenance
		"Project": "r",  # must read Project or the project-field selector is empty
		"Petty Cash Request": "cr",  # raises requests — create + read only
		"Expense Entry": "cr",  # raises expenses — create + read only
		"Lead": "",  # Sales > Leads — no access
		"Purchase Order": "r",  # reads the order it receives against
	},
	"Procurement Officer": {
		"Labour Cost Booking": "",  # every worker's pay: finance only
		"Client Bill": "",  # claims to the client
		"Request for Quotation": "crwdsx",
		"Supplier Quotation": "crwdsx",
		"Subcontractor Work Order": "crwdsx",  # full — Procurement owns the commitment doc
		"Measurement Book": "",  # no access at all
		"Subcontractor Bill": "crw",  # prepares bills; QS submits, so no D/S/X
		"Machinery": "crwd",  # register — full (buys/hires plant)
		"Machinery Usage": "r",  # read-only (usage is the basis for hire bills)
		"Supplier": "crwd",  # full — maintains the subcontractor/supplier master
		"Petty Cash Request": "cr",  # raises requests — create + read only
		"Expense Entry": "cr",  # raises expenses — create + read only
		"Payment Entry": "r",  # advances/payments — read-only
		"Purchase Order": "crwdsx",
	},
	# Supplier + Purchase Invoice are intentionally OMITTED for the Site Engineer: it reads the
	# Subcontractor Work Order / Bill, which Link to Supplier / Purchase Invoice, so the read-mirror
	# grants a bare read on those targets (to resolve the WO/Bill's party + invoice). A hard "no
	# access" therefore can't be asserted at the DocPerm layer; the Subcontractors / Supplier-Bill
	# SCREENS are hidden at the Vue layer (roles.js) instead.
	"Quantity Surveyor": {
		"Labour Cost Booking": "",  # every worker's pay: finance only
		"Client Bill": "crwd",  # claims to the client
		# Manages leads but does not convert them (client decision, 2026-12-16): no create.
		"Customer": "r",
		"Stock Entry": "r",  # reads Material Issues to reconcile against the BOQ (ISS-474)
		"Request for Quotation": "",  # RFQ / quotations: Director + Procurement only
		"Supplier Quotation": "",
		"Supplier": "crwd",  # full — QS maintains subcontractors (per the QS ruling)
		"Subcontractor Work Order": "crwdsx",  # full
		"Subcontractor Bill": "crwdsx",  # full — QS raises + submits progress bills
		"Measurement Book": "crwd",  # full — QS records + certifies measurements
		"Labour Attendance Register": "r",  # derived register — read-only
		"Overtime Attendance Register": "r",  # derived register — read-only
		"Expense Entry": "cr",  # raises expenses — create + read
		"Sales Invoice": "r",  # read-only (billing context, not raising)
		"Project": "r",  # must read Project or the project-field selector is empty
		"Lead": "crwd",  # Sales > Leads — manages them (converting needs Customer create: no)
		"GL Entry": "",  # no General Ledger / profit and loss (2026-12-15)
		"Stock Ledger Entry": "r",  # the Stock Ledger report on the Stock workspace (2026-12-15)
		# Read only, on their own projects: checks orders and updates a Rate Master from one.
		"Purchase Order": "r",
	},
	"Site Engineer": {
		"Labour Cost Booking": "",  # every worker's pay: finance only
		"Client Bill": "",  # claims to the client
		"Request for Quotation": "",  # RFQ / quotations: Director + Procurement only
		"Supplier Quotation": "",
		"Measurement Book": "cr",  # raise only — create + read, no edit/delete/certify
		"Payment Entry": "",  # advances — no access
		"Employee": "crw",  # Field Employee — create + edit, no delete
		"Crew": "crwd",  # full
		"Field Attendance": "crwdsx",  # the muster — full
		"Labour Attendance Register": "r",  # derived register — read-only
		"Overtime Attendance Register": "r",  # derived register — read-only
		"Machinery": "r",  # register — read-only
		"Machinery Usage": "crwdsx",  # usage log — submittable: the Site Engineer submits, cancels and amends
		# if_owner scopes write/delete per-document, so a doc-less has_permission reports only create
		# + read here; editing/deleting their OWN draft (owner = beneficiary) is covered per-record in
		# test_petty_cash, and surfaced to the SPA as writeScope/deleteScope = "own".
		"Expense Entry": "cr",
		"Project": "r",  # must read Project or the project-field selector is empty
		"Lead": "",  # Sales > Leads — no access
		"Purchase Order": "r",  # confirms deliveries against it; never raises or changes one
	},
	"Estimator": {
		"Labour Cost Booking": "",  # every worker's pay: finance only
		"Client Bill": "",  # claims to the client
		# Converts won leads into customers (client decision, 2026-12-16); edits none.
		"Customer": "cr",
		"Request for Quotation": "",  # RFQ / quotations: Director + Procurement only
		"Supplier Quotation": "",
		"Supplier": "r",  # read-only
		"Subcontractor Work Order": "r",  # read-only
		"Measurement Book": "r",  # read-only
		"Subcontractor Bill": "",  # no access at all
		"Sales Invoice": "r",  # read-only (billing context)
		"Payment Entry": "r",  # customer advances — read-only
		"Petty Cash Request": "cr",  # create + read
		"Expense Entry": "cr",  # create + read
		"Project": "r",
		"Lead": "crwd",  # Sales > Leads — full (they price the enquiry)
		"Purchase Order": "",  # no access
	},
	# Customer + Supplier are OMITTED for HR Manager: both survive as a bare read via the
	# linked-master read-mirror (HR reads Project/Employee), so a hard "no access" can't be
	# asserted at the DocPerm layer — the Customer/Supplier SCREENS are hidden at the Vue layer.
	"HR Manager": {
		"Labour Cost Booking": "",  # every worker's pay: finance only
		"Request for Quotation": "",  # RFQ / quotations: Director + Procurement only
		"Supplier Quotation": "",
		"Employee": "crwd",  # Field Employee — full
		"Crew": "crwd",  # full
		"Labour Attendance Register": "crd",  # keeps the books: add + delete, no edit
		"Overtime Attendance Register": "crd",  # keeps the books: add + delete, no edit
		"Petty Cash Request": "cr",  # create + read
		"Expense Entry": "cr",  # create + read
		"Payment Entry": "",  # advances — no access
		"Sales Invoice": "",  # no access
		"Purchase Invoice": "",  # supplier bill — no access
		"Machinery": "",  # equipment — no access
		"Subcontractor Work Order": "",  # subcontract — no access
		"Lead": "",  # Sales > Leads — no access
	},
	"Accountant": {
		"Labour Cost Booking": "crwdsx",  # every worker's pay: finance only
		"Client Bill": "r",  # claims to the client
		"Request for Quotation": "",  # RFQ / quotations: Director + Procurement only
		"Supplier Quotation": "",
		"Supplier": "crwd",  # full — maintains subcontractors
		"Subcontractor Work Order": "r",  # read-only
		"Measurement Book": "r",  # read-only
		"Subcontractor Bill": "crwdsx",  # full — owns bill posting
		"Purchase Invoice": "crwdsx",  # Supplier Bill — full
		"Customer": "crwd",  # full
		"Sales Invoice": "crwdsx",  # full
		"Payment Entry": "crwdsx",  # full (customer/supplier advances + payments)
		"Petty Cash Request": "crwd",  # full (not submittable, so S/X are N/A)
		"Expense Entry": "crwdsx",  # full
		"Employee": "r",  # Field Employee — read-only
		"Field Attendance": "r",  # read-only
		"Crew": "",  # no access
		"Machinery": "r",  # read-only
		"Machinery Usage": "r",  # read-only
		"Machinery Type": "r",  # read (selector)
		"Project": "r",
	},
}


class TestPersonaCrudMatrix(_PersonaBase):
	"""Per-persona DocPerm matrices, asserted end to end: re-apply the authoritative setup
	(so the test reflects the CURRENT perm maps, not whatever the site drifted to), then check
	each persona user's effective has_permission per ptype per doctype."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# Re-converge every matrix to the code — same call the resync patch runs — so the
		# assertions test the maps, independent of the site's migration history. Commit it
		# (it's idempotent site config, not test data) so it survives the per-test rollback
		# and both persona tests see the same applied perms.
		from buildsuite_core.permissions.setup import setup_record_permissions

		setup_record_permissions()
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the matrix must outlive the per-test rollback (see above)
		frappe.clear_cache()

	def _allowed(self, email, doctype, ptype):
		return bool(frappe.has_permission(doctype, ptype=ptype, user=email))

	def _assert_persona_matrix(self, persona, matrix):
		email = self._make_user(persona)
		# Sanity: the persona granted exactly its managed role (no stray System Manager that
		# would mask a missing grant behind super-admin access).
		roles = self._roles(email)
		self.assertIn(PERSONA_ROLE[persona], roles)
		self.assertNotIn("System Manager", roles)

		for doctype, expected in matrix.items():
			if not frappe.db.exists("DocType", doctype):
				self.skipTest(f"DocType {doctype!r} not installed on this site")
			submittable = frappe.db.get_value("DocType", doctype, "is_submittable")
			universe = _SUB_UNIVERSE if submittable else _NONSUB_UNIVERSE
			for letter in universe:
				should = letter in expected
				for ptype in _LETTER_PTYPES[letter]:
					with self.subTest(persona=persona, doctype=doctype, ptype=ptype):
						self.assertEqual(
							self._allowed(email, doctype, ptype),
							should,
							f"{persona} {'should' if should else 'should NOT'} have "
							f"{ptype!r} on {doctype!r} (wanted {expected or 'no access'!r})",
						)

	def test_running_the_matrix_again_adds_no_duplicate_rule(self):
		"""Frappe's add_permission looks only for a rule with if_owner off, so an "Only If Creator"
		rule (petty cash, expenses, the site team's own material requests) used to gain a copy on
		every run. One rule per role, doctype, level and if_owner, however often it runs."""
		from buildsuite_core.permissions.setup import restore_role_permissions

		def rules():
			return frappe.db.sql(
				"""select parent, role, permlevel, if_owner, count(*) from `tabCustom DocPerm`
				where parent in ('Petty Cash Request', 'Expense Entry', 'Material Request')
				group by parent, role, permlevel, if_owner""",
			)

		restore_role_permissions()
		before = rules()
		restore_role_permissions()
		self.assertEqual(rules(), before)
		self.assertEqual([r for r in before if r[4] > 1], [])

	def test_site_team_and_raise_own_roles_change_only_their_own_records(self):
		"""Doc-less checks say only create + read for an own-scoped right; per record, the owner may
		edit / delete and someone else may not."""
		cases = (
			("Site Engineer", "Material Request", ("delete",)),
			("Foreman / Supervisor", "Material Request", ("delete",)),
			("Store Keeper", "Petty Cash Request", ("write", "delete")),
			("Procurement Officer", "Expense Entry", ("write", "delete")),
			("HR Manager", "Petty Cash Request", ("write", "delete")),
			("Estimator", "Expense Entry", ("write", "delete")),
		)
		for persona, doctype, ptypes in cases:
			with self.subTest(persona=persona, doctype=doctype):
				user = self._make_user(persona)
				mine = frappe.new_doc(doctype)
				mine.owner = user
				theirs = frappe.new_doc(doctype)
				theirs.owner = "Administrator"
				for ptype in ptypes:
					self.assertFalse(frappe.has_permission(doctype, ptype, user=user))
					self.assertTrue(frappe.has_permission(doctype, ptype, doc=mine, user=user), ptype)
					self.assertFalse(frappe.has_permission(doctype, ptype, doc=theirs, user=user), ptype)

	def test_director_matrix(self):
		self._assert_persona_matrix("Director / Owner", PERSONA_CRUD_MATRIX["Director / Owner"])

	def test_foreman_matrix(self):
		self._assert_persona_matrix("Foreman / Supervisor", PERSONA_CRUD_MATRIX["Foreman / Supervisor"])

	def test_pm_matrix(self):
		self._assert_persona_matrix("Project Manager", PERSONA_CRUD_MATRIX["Project Manager"])

	def test_store_keeper_matrix(self):
		self._assert_persona_matrix("Store Keeper", PERSONA_CRUD_MATRIX["Store Keeper"])

	def test_procurement_officer_matrix(self):
		self._assert_persona_matrix("Procurement Officer", PERSONA_CRUD_MATRIX["Procurement Officer"])

	def test_site_engineer_matrix(self):
		self._assert_persona_matrix("Site Engineer", PERSONA_CRUD_MATRIX["Site Engineer"])

	def test_qs_matrix(self):
		self._assert_persona_matrix("Quantity Surveyor", PERSONA_CRUD_MATRIX["Quantity Surveyor"])

	def test_estimator_matrix(self):
		self._assert_persona_matrix("Estimator", PERSONA_CRUD_MATRIX["Estimator"])

	def test_hr_manager_matrix(self):
		self._assert_persona_matrix("HR Manager", PERSONA_CRUD_MATRIX["HR Manager"])

	def test_accountant_matrix(self):
		self._assert_persona_matrix("Accountant", PERSONA_CRUD_MATRIX["Accountant"])

	def test_who_reads_and_writes_others_addresses_and_contacts(self):
		"""Address and Contact can't sit in the matrix above: Frappe's own "All" rule lets anyone
		create one and read their OWN, so a doctype-level check says yes for everyone. What matters
		is reading (and changing) one someone else made. Readers: whoever records a receipt, writes a
		bill or an invoice (the PM, for the supplier bills they raise), or converts leads. Writers:
		the lead converters (their lead's address and contact on conversion; the QS manages leads
		but does not convert them). The project scope registry then narrows each to the user's
		projects; the records here reach the user's project (a supplier with an order on it) or are
		the company's own, so only the DocPerm decides. (Whether the PM reads ANOTHER project's is
		test_project_scope's.)"""
		company = frappe.db.get_value("Company", {}, "name")
		project = self._make_project(company=company).name
		supplier = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Matrix {frappe.generate_hash(length=6)}",
				"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}, "name"),
			}
		).insert(ignore_permissions=True)
		due = frappe.utils.add_days(frappe.utils.nowdate(), 7)
		frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": supplier.name,
				"company": company,
				"project": project,
				"schedule_date": due,
				"items": [
					{
						"item_code": frappe.db.get_value("Item", {"is_stock_item": 1, "disabled": 0}, "name"),
						"qty": 1,
						"rate": 1,
						"schedule_date": due,
						"warehouse": frappe.db.get_value(
							"Warehouse", {"is_group": 0, "company": company}, "name"
						),
					}
				],
			}
		).insert(ignore_permissions=True, ignore_mandatory=True)
		address = frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": f"Matrix {frappe.generate_hash(length=6)}",
				"address_type": "Billing",
				"address_line1": "1 Matrix Road",
				"city": "Lagos",
				"country": frappe.db.get_value("Company", company, "country") or "Nigeria",
				"links": [{"link_doctype": "Company", "link_name": company}],
			}
		).insert(ignore_permissions=True)
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": f"Matrix {frappe.generate_hash(length=6)}",
				"links": [{"link_doctype": "Supplier", "link_name": supplier.name}],
			}
		).insert(ignore_permissions=True)
		readers = (
			"Site Engineer",
			"Foreman / Supervisor",
			"Store Keeper",
			"Procurement Officer",
			"Estimator",
			"Accountant",
			"Project Manager",
		)
		writers = {"Estimator"}
		for persona in (*readers, "Quantity Surveyor", "HR Manager"):
			email = self._make_user(persona)
			team = frappe.get_doc("Project", project)
			team.append("custom_team_members", {"user": email})
			team.save(ignore_permissions=True)
			for doc in (address, contact):
				with self.subTest(persona=persona, doctype=doc.doctype):
					self.assertEqual(
						bool(frappe.has_permission(doc.doctype, "read", doc=doc, user=email)),
						persona in readers,
					)
					self.assertEqual(
						bool(frappe.has_permission(doc.doctype, "write", doc=doc, user=email)),
						persona in writers,
					)

	# ERPNext transactional doctypes no construction persona should ever browse. The per-persona
	# matrices above only police the ~dozen entities each one lists — they say nothing about the
	# hundreds of OTHER ERPNext doctypes, which is exactly how the read-mirror leaked `read` across
	# all of Manufacturing / CRM. This is the negative footprint guard for that class of over-reach:
	# a persona may hold `select` (pick a reference), but never `read` (list / open / browse).
	_FORBIDDEN_READ = (
		"BOM",
		"Work Order",
		"Job Card",
		"Production Plan",
		# Lead is NOT here: Sales > Leads is a BuildSuite surface (LEAD_ROLE_PERMS); each persona's
		# Lead access is pinned in PERSONA_CRUD_MATRIX instead.
		"Opportunity",
		"Prospect",
		"Pricing Rule",
		"Loyalty Program",
		"POS Profile",
	)

	def test_no_persona_can_read_the_erpnext_transactional_surface(self):
		for persona in PERSONA_CRUD_MATRIX:
			email = self._make_user(persona)
			for doctype in self._FORBIDDEN_READ:
				if not frappe.db.exists("DocType", doctype):
					continue
				with self.subTest(persona=persona, doctype=doctype):
					self.assertFalse(
						self._allowed(email, doctype, "read"),
						f"{persona} must NOT read {doctype!r} — ERPNext footprint leak "
						f"(a `select` grant for a picker is fine, `read` is not)",
					)


class TestDirectorReadOnly(_PersonaBase):
	"""ISS-473: the Director reads Requests for Quotation and Supplier Quotations, and reads and deletes
	Schedule Snapshots, and the patch for existing sites removes exactly those rights."""

	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.clear_cache)

	def _rule(self, doctype, role):
		return frappe.db.get_value(
			"Custom DocPerm",
			{"parent": doctype, "role": role, "permlevel": 0},
			["read", "write", "create", "delete", "submit", "cancel", "amend", "email", "report", "print"],
			as_dict=True,
		)

	def test_the_patch_removes_exactly_the_director_write_rights(self):
		from frappe.permissions import add_permission, update_permission_property

		from buildsuite_core.patches.director_read_only_quotations_and_snapshots import execute
		from buildsuite_core.permissions.setup import DIRECTOR_READ_ONLY_REMOVALS

		# A site from before ISS-473: the Director held everything on all three.
		for doctype in DIRECTOR_READ_ONLY_REMOVALS:
			add_permission(doctype, "BuildSuite Director", 0)
			for ptype in (
				"read",
				"write",
				"create",
				"delete",
				"report",
				"print",
				"submit",
				"cancel",
				"amend",
			):
				update_permission_property(doctype, "BuildSuite Director", 0, ptype, 1, validate=False)
		officer = self._rule("Request for Quotation", "BuildSuite Procurement Officer")
		execute()

		for doctype, removed in DIRECTOR_READ_ONLY_REMOVALS.items():
			rule = self._rule(doctype, "BuildSuite Director")
			for ptype in ("read", "report", "print"):
				with self.subTest(doctype=doctype, kept=ptype):
					self.assertEqual(rule[ptype], 1)
			for ptype in removed:
				if ptype in rule:
					with self.subTest(doctype=doctype, removed=ptype):
						self.assertEqual(rule[ptype], 0)
		self.assertEqual(self._rule("Schedule Snapshot", "BuildSuite Director").delete, 1)
		# Another role's rule on the same doctype is untouched.
		self.assertEqual(self._rule("Request for Quotation", "BuildSuite Procurement Officer"), officer)

	def test_a_director_reads_but_cannot_change_a_quotation_or_a_snapshot(self):
		from buildsuite_core.permissions.setup import remove_director_write_rights

		remove_director_write_rights()
		director = self._make_user("Director / Owner")
		for doctype in ("Request for Quotation", "Supplier Quotation"):
			doc = frappe.get_doc({"doctype": doctype, "docstatus": 0})
			with self.subTest(doctype=doctype):
				self.assertTrue(frappe.has_permission(doctype, "read", doc=doc, user=director))
				for ptype in ("create", "write", "delete", "submit"):
					self.assertFalse(frappe.has_permission(doctype, ptype, doc=doc, user=director), ptype)
		snap = frappe.get_doc({"doctype": "Schedule Snapshot"})
		self.assertTrue(frappe.has_permission("Schedule Snapshot", "read", doc=snap, user=director))
		self.assertTrue(frappe.has_permission("Schedule Snapshot", "delete", doc=snap, user=director))
		for ptype in ("create", "write"):
			self.assertFalse(
				frappe.has_permission("Schedule Snapshot", ptype, doc=snap, user=director), ptype
			)


class TestPmQsFinanceReportsAndQsStock(_PersonaBase):
	"""2026-12-15: the PM and the QS see neither the General Ledger nor the profit and loss, and the QS
	gets the Stock workspace and its stock reports. The patch for existing sites removes exactly the
	PM and QS rows and adds only the QS stock grants."""

	_FINANCE_REPORTS = ("General Ledger", "Profit and Loss Statement", "BuildSuite Profit and Loss")
	_STOCK_REPORTS = ("BuildSuite Material at Site", "BuildSuite Stock Ledger", "BuildSuite Stock Dashboard")

	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.clear_cache)

	def _report_roles(self, report):
		return set(
			frappe.get_all("Has Role", filters={"parenttype": "Report", "parent": report}, pluck="role")
		)

	def _add_report_role(self, report, role):
		if role not in self._report_roles(report):
			frappe.get_doc(
				{
					"doctype": "Has Role",
					"parenttype": "Report",
					"parentfield": "roles",
					"parent": report,
					"role": role,
				}
			).insert(ignore_permissions=True)
		frappe.clear_document_cache("Report", report)

	def _gl_rule(self, role):
		return frappe.db.get_value(
			"Custom DocPerm",
			{"parent": "GL Entry", "role": role, "permlevel": 0},
			["read", "report", "export", "print"],
			as_dict=True,
		)

	def _can_open(self, email, report):
		frappe.set_user(email)
		try:
			return bool(frappe.get_cached_doc("Report", report).is_permitted())
		finally:
			frappe.set_user("Administrator")

	def _skip_unless_reports(self, reports):
		for report in reports:
			if not frappe.db.exists("Report", report):
				self.skipTest(f"Report {report!r} not installed on this site")

	def test_the_patch_removes_exactly_the_pm_and_qs_finance_report_access(self):
		from buildsuite_core.patches.pm_qs_finance_reports_qs_stock import execute
		from buildsuite_core.permissions.setup import _READ, _upgrade_role_perms

		self._skip_unless_reports(self._FINANCE_REPORTS)
		pm_qs = ("BuildSuite PM", "BuildSuite QS")
		kept = ("BuildSuite Director", "BuildSuite Accountant")
		# A site from before: the PM and the QS on all three reports and reading GL Entry.
		for report in self._FINANCE_REPORTS:
			for role in (*pm_qs, *kept):
				self._add_report_role(report, role)
		_upgrade_role_perms("GL Entry", {role: _READ for role in (*pm_qs, *kept)})
		director_rule = self._gl_rule("BuildSuite Director")

		execute()
		execute()  # idempotent

		for report in self._FINANCE_REPORTS:
			roles = self._report_roles(report)
			with self.subTest(report=report):
				self.assertFalse(roles & set(pm_qs), f"{report}: {roles & set(pm_qs)} still there")
				self.assertTrue(set(kept) <= roles, f"{report}: lost {set(kept) - roles}")
		for role in pm_qs:
			rule = self._gl_rule(role)
			with self.subTest(role=role):
				self.assertFalse(rule and any(rule.values()), f"{role} still reads GL Entry: {rule}")
		# Another role's GL Entry rule is untouched.
		self.assertEqual(self._gl_rule("BuildSuite Director"), director_rule)

	def test_pm_and_qs_cannot_open_the_general_ledger_or_the_profit_and_loss(self):
		from buildsuite_core.permissions.setup import (
			remove_pm_qs_finance_report_access,
			setup_project_finance_report_access,
		)

		self._skip_unless_reports(self._FINANCE_REPORTS)
		setup_project_finance_report_access()
		remove_pm_qs_finance_report_access()
		users = {
			p: self._make_user(p)
			for p in ("Project Manager", "Quantity Surveyor", "Director / Owner", "Accountant")
		}
		for persona, email in users.items():
			allowed = persona in ("Director / Owner", "Accountant")
			for report in self._FINANCE_REPORTS:
				with self.subTest(persona=persona, report=report):
					self.assertEqual(self._can_open(email, report), allowed)
			with self.subTest(persona=persona, doctype="GL Entry"):
				self.assertEqual(bool(frappe.has_permission("GL Entry", "read", user=email)), allowed)

	def test_the_profit_and_loss_endpoint_refuses_the_pm_and_the_qs(self):
		from buildsuite_core.api.finance_report import profit_and_loss
		from buildsuite_core.permissions.setup import remove_pm_qs_finance_report_access

		self._skip_unless_reports(("BuildSuite Profit and Loss",))
		remove_pm_qs_finance_report_access()
		for persona in ("Project Manager", "Quantity Surveyor"):
			email = self._make_user(persona)
			frappe.set_user(email)
			try:
				with self.subTest(persona=persona):
					self.assertRaises(frappe.PermissionError, profit_and_loss)
			finally:
				frappe.set_user("Administrator")

	def test_qs_sees_the_stock_workspace_and_opens_the_stock_reports(self):
		from buildsuite_core.api.workspace_setting import get_visible_workspaces
		from buildsuite_core.patches.pm_qs_finance_reports_qs_stock import execute

		self._skip_unless_reports(self._STOCK_REPORTS)
		if not frappe.db.exists("BuildSuite Workspace", "stock"):
			self.skipTest("Stock workspace not seeded on this site")
		pm_rule = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": "Stock Ledger Entry", "role": "BuildSuite PM", "permlevel": 0},
			["read", "write"],
			as_dict=True,
		)
		execute()
		execute()  # idempotent: no duplicate rows
		self.assertEqual(
			frappe.db.count("BuildSuite Workspace Role", {"parent": "stock", "role": "BuildSuite QS"}), 1
		)
		for report in self._STOCK_REPORTS:
			with self.subTest(report=report):
				self.assertEqual(sorted(self._report_roles(report)).count("BuildSuite QS"), 1)

		qs = self._make_user("Quantity Surveyor")
		for report in self._STOCK_REPORTS:
			with self.subTest(report=report):
				self.assertTrue(self._can_open(qs, report))
		# Only the stock reports: the consumption report stays as it was (not the QS).
		if frappe.db.exists("Report", "BuildSuite Consumption by Cost Code"):
			self.assertFalse(self._can_open(qs, "BuildSuite Consumption by Cost Code"))
		self.assertTrue(frappe.has_permission("Stock Ledger Entry", "read", user=qs))
		for ptype in ("write", "create", "delete"):
			self.assertFalse(frappe.has_permission("Stock Ledger Entry", ptype, user=qs), ptype)
		frappe.set_user(qs)
		try:
			self.assertIn("stock", [w["slug"] for w in get_visible_workspaces()])
		finally:
			frappe.set_user("Administrator")
		# Another role's Stock Ledger Entry rule is untouched.
		self.assertEqual(
			frappe.db.get_value(
				"Custom DocPerm",
				{"parent": "Stock Ledger Entry", "role": "BuildSuite PM", "permlevel": 0},
				["read", "write"],
				as_dict=True,
			),
			pm_rule,
		)


class TestPickerSelectPermissions(_PersonaBase):
	"""Picker-only reference masters grant `select` (link-field resolution), not `read`.

	The picker (frappe.get_list) honours `select`, so dropdowns keep populating, but the persona
	can no longer list / report / export the master. Masters with their own screen (Account) keep
	read; masters that maintain the master (Procurement on Trade) keep full CRWD."""

	def setUp(self):
		super().setUp()
		from buildsuite_core.permissions.setup import (
			setup_estimation_master_permissions,
			setup_subcontract_permissions,
		)

		setup_estimation_master_permissions()
		setup_subcontract_permissions()
		frappe.clear_cache()

	def test_uom_is_select_only_for_estimation(self):
		email = self._make_user("Estimator")
		frappe.set_user(email)
		try:
			self.assertFalse(frappe.has_permission("UOM", "read"))
			self.assertTrue(frappe.has_permission("UOM", "select"))
			frappe.get_list("UOM", fields=["name"], limit_page_length=1)  # picker: no PermissionError
		finally:
			frappe.set_user("Administrator")

	def test_trade_masters_select_only_for_read_roles(self):
		email = self._make_user("Quantity Surveyor")
		frappe.set_user(email)
		try:
			for dt in ("Construction Trade", "Subcontract Delivery Type"):
				self.assertFalse(frappe.has_permission(dt, "read"), dt)
				self.assertTrue(frappe.has_permission(dt, "select"), dt)
				frappe.get_list(dt, fields=["name"], limit_page_length=1)
		finally:
			frappe.set_user("Administrator")

	def test_procurement_keeps_full_on_trade(self):
		email = self._make_user("Procurement Officer")
		frappe.set_user(email)
		try:
			self.assertTrue(frappe.has_permission("Construction Trade", "read"))
			self.assertTrue(frappe.has_permission("Construction Trade", "write"))
		finally:
			frappe.set_user("Administrator")

	def test_tax_templates_select_but_account_keeps_read(self):
		email = self._make_user("Project Manager")  # a billing-picker role
		frappe.set_user(email)
		try:
			self.assertFalse(frappe.has_permission("Purchase Taxes and Charges Template", "read"))
			self.assertTrue(frappe.has_permission("Purchase Taxes and Charges Template", "select"))
			# Account keeps read — it has a Finance Accounts screen + the disburse/JE context reads it.
			self.assertTrue(frappe.has_permission("Account", "read"))
		finally:
			frappe.set_user("Administrator")


class TestResourcePermissionDerivation(_PersonaBase):
	"""Backend-derived UI gating (``api.permission.get_resource_permissions``).

	Stage 1 of retiring the hand-maintained frontend matrix (``roles.js`` ``PERSONA_CAPS`` /
	``_MODULE_ACCESS``): the SPA will read this payload instead. The contract that makes the
	swap safe is asserted here — for every persona and every mapped resource, the payload's
	caps EQUAL ``frappe.has_permission`` on the backing Doctype. If they ever diverge, the
	derivation is wrong, not the matrix.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# Same convergence the resync patch / CRUD-matrix test runs, so this reflects the
		# current perm maps rather than the site's migration history.
		from buildsuite_core.permissions.setup import setup_record_permissions

		setup_record_permissions()
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- as TestPersonaCrudMatrix: outlives the per-test rollback
		frappe.clear_cache()

	def test_resource_map_targets_are_real_doctypes(self):
		# The map is the single source of the key→Doctype correspondence; a typo here would
		# silently degrade a resource to "no access" in the derived payload.
		for key, doctype in RESOURCE_DOCTYPES.items():
			with self.subTest(resource=key):
				self.assertTrue(
					frappe.db.exists("DocType", doctype),
					f"resource {key!r} → {doctype!r} is not an installed DocType",
				)

	def test_payload_matches_has_permission_per_persona(self):
		for persona in PERSONA_ROLE:
			email = self._make_user(persona)
			frappe.set_user(email)
			try:
				payload = get_resource_permissions()
			finally:
				frappe.set_user("Administrator")

			# Every persona in PERSONA_ROLE can open the app, so the payload is populated.
			self.assertTrue(payload, f"{persona} got an empty resource payload")
			self.assertEqual(set(payload), set(RESOURCE_DOCTYPES), f"{persona}: key set drift")

			for key, doctype in RESOURCE_DOCTYPES.items():
				caps = payload[key]
				# The one exception: the Director's write and submit on Purchase Order / Material
				# Request are for workflow status steps only (permissions.procurement_status), so the
				# payload reports neither.
				status_steps_only = doctype in STATUS_STEP_DOCTYPES and writes_only_as_director(
					doctype, email
				)
				# create / read / submit are reported verbatim — Frappe never owner-scopes them.
				for cap, ptype in (("c", "create"), ("r", "read"), ("x", "submit")):
					expected = bool(frappe.has_permission(doctype, ptype=ptype, user=email))
					if status_steps_only and ptype == "submit":
						expected = False
					with self.subTest(persona=persona, resource=key, ptype=ptype):
						self.assertEqual(
							caps[cap],
							expected,
							f"{persona}: {key} ({doctype}) {ptype} — payload {caps[cap]} "
							f"≠ has_permission {expected}",
						)
				# write / delete: granted outright ("all") OR only on own records via if_owner
				# ("own"); the payload surfaces both as a capability + scope. has_permission alone
				# reports an if_owner-only grant as False (it's resolved per-document), so resolve
				# the owner-aware role perms here.
				owner_perms = frappe.permissions.get_role_permissions(doctype, user=email, is_owner=True)
				ifo = owner_perms.get("if_owner") or {}
				for cap, ptype, scope_key in (("e", "write", "writeScope"), ("d", "delete", "deleteScope")):
					expected_scope = (
						"all" if owner_perms.get(ptype) else ("own" if ifo.get(ptype) else "none")
					)
					if status_steps_only and ptype == "write":
						expected_scope = "none"
					with self.subTest(persona=persona, resource=key, ptype=ptype):
						self.assertEqual(
							caps[scope_key],
							expected_scope,
							f"{persona}: {key} ({doctype}) {scope_key} — {caps[scope_key]} ≠ {expected_scope}",
						)
						self.assertEqual(caps[cap], expected_scope != "none")
						self.assertEqual(caps[scope_key] == "none", not caps[cap])

	def test_subcontractor_and_supplier_are_identical_aliases(self):
		# Both keys back onto the Supplier doctype (a subcontractor IS a Supplier of type
		# "Subcontractor"), so their caps MUST be identical for every persona — they can't be
		# gated apart. Guards against a future remap that would silently reintroduce the old
		# hand-matrix's impossible split. See permissions/resource_map.py.
		self.assertEqual(RESOURCE_DOCTYPES["subcontractor"], RESOURCE_DOCTYPES["supplier"])
		for persona in PERSONA_ROLE:
			email = self._make_user(persona)
			frappe.set_user(email)
			try:
				payload = get_resource_permissions()
			finally:
				frappe.set_user("Administrator")
			with self.subTest(persona=persona):
				self.assertEqual(
					payload["subcontractor"],
					payload["supplier"],
					f"{persona}: subcontractor and supplier caps diverged (same doctype)",
				)

	def test_denied_user_gets_empty_payload(self):
		# A user with no BuildSuite role can't open the app; the derived payload must be empty
		# (never a partial grant leaked through the picker read-mirror).
		email = f"noaccess-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "NoAccess",
				"user_type": "System User",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		frappe.set_user(email)
		try:
			self.assertEqual(get_resource_permissions(), {})
		finally:
			frappe.set_user("Administrator")

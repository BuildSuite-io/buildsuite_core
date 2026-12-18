# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Project Scope Settings is new. Add the rules BuildSuite ships (Subcontractor Bill: a user who
sees only their projects' documents sees only their projects' bills, plus the ones they raised), as
standard rows, where the settings have no row for that doctype yet.

Add-only: no rule is changed or removed, and a standard rule a site later disables stays disabled
(its row is still there). It narrows reads, it grants nothing; the personas that see every
project's documents (Document Visibility, seeded for the Director, the admins, the Procurement
Officer and the Accountant) keep every bill."""

from buildsuite_core.buildsuite_core.doctype.project_scope_settings.project_scope_settings import (
	seed_standard_rules,
)


def execute():
	seed_standard_rules()

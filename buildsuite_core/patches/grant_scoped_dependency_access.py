# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The project scope registry's grants, on existing sites. Each right is narrowed by
permissions/project_scope to the records that reach the user's projects (a team-scoped user), so
these replace code that ran as Administrator or saved with ignore_permissions:

- the lead managers (Administrator, Director, Estimator, QS) create the Customer a lead converts to,
  and create / write Address and Contact (ERPNext's conversion links and marks the lead's own);
- whoever writes supplier bills or sales invoices (Administrator, Director, PM, Accountant) reads
  Address and Contact (ERPNext renders the party's on the document as the person);
- whoever edits a supplier or customer creates / writes Contact (its primary contact);
- the Foreman reads Subcontractor Work Orders (the daily headcount picks them), with the read on
  their lines and the pick on their links.

Additive and idempotent (permissions.setup.grant_missing_scoped_dependency_permissions): a right a
role already has is never lowered and no rule is removed.
"""

from buildsuite_core.permissions.setup import grant_missing_scoped_dependency_permissions


def execute():
	grant_missing_scoped_dependency_permissions()

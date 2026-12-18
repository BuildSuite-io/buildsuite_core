# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The Estimator and the QS on the Sales workspace, on existing sites (client decision, 2026-12-16):
they are added to the workspace's Visible To and to the Lost Quotations report ("Why we lose") where
missing. They already manage leads and quotations. The PM is not added. Nothing is removed.

Idempotent."""

from buildsuite_core.permissions.setup import grant_sales_workspace_access


def execute():
	grant_sales_workspace_access()

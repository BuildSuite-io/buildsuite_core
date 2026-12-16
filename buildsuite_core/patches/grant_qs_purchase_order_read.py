# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Quantity Surveyor on existing sites: read-only access to Purchase Orders, so the QS can update a
Construction Rate Master from a submitted order (api/rate_master.update_rates_from_po).

Only the QS's Purchase Order rule is touched: created where the QS has none, otherwise read, report,
export and print are turned on where missing (never lowered); then read on the order's child tables
and pick on its link targets for the QS, as a fresh install gives them
(permissions.setup.grant_qs_purchase_order_read). The matrix is not re-applied and nothing is
removed. Which orders the QS sees follows their project visibility
(permissions/purchase_order.py).

Idempotent."""

from buildsuite_core.permissions.setup import grant_qs_purchase_order_read


def execute():
	grant_qs_purchase_order_read()

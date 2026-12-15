# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Project Manager and Quantity Surveyor on existing sites (an approved change):

- The PM and the QS no longer see the General Ledger or the profit and loss: their roles come off
  ERPNext's General Ledger and Profit and Loss Statement and our Profit and Loss report, and the
  read on GL Entry those reports needed is turned off (permissions.setup.
  remove_pm_qs_finance_report_access). No other role is touched.
- The QS gets the Stock workspace: it sees the workspace, opens Material at Site, the Stock Ledger
  and the Stock Dashboard, and reads Stock Ledger Entry (permissions.setup.grant_qs_stock_access).
  Added where missing, never lowered.

Idempotent."""

from buildsuite_core.permissions.setup import grant_qs_stock_access, remove_pm_qs_finance_report_access


def execute():
	remove_pm_qs_finance_report_access()
	grant_qs_stock_access()

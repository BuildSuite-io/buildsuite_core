# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Confirming a delivery on existing sites (BuildSuite Field and the desk alike).

- The Site Engineer and the Foreman read purchase orders (read-only), with the read on the order's
  child tables and the pick on its links that a fresh install gives them.
- Every role that may create a Purchase Receipt reads Address and Contact: ERPNext fills a new
  receipt's supplier and company address and contact with the person's own permission, so a
  pick-only rule refused the receipt.

Additive and idempotent (permissions.setup.grant_missing_delivery_permissions): a permission a role
already has is never lowered and no rule is removed.
"""

from buildsuite_core.permissions.setup import grant_missing_delivery_permissions


def execute():
	grant_missing_delivery_permissions()

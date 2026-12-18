# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Backend extension points: named hooks another app lists in its own hooks.py.

    # acme/hooks.py
    buildsuite_boq_revision_created = ["acme.boq.copy_extra_rows"]

Every installed app's functions run, in app install order. Frappe returns the hooks of INSTALLED
apps only, so a hook is active on a site exactly when its app is installed there. The hooks Core
raises are listed in docs/extension-sdk-guide.md ("Backend hooks")."""

import frappe


def call_hooks(hook: str, *args, **kwargs) -> None:
	"""Call every function listed under ``hook``, in app install order."""
	for path in frappe.get_hooks(hook) or []:
		frappe.get_attr(path)(*args, **kwargs)


def chain_hooks(hook: str, value, *args, **kwargs):
	"""Pass ``value`` through every function listed under ``hook``: each gets the previous one's
	result as its first argument (then ``args``) and returns the new value. A function that returns
	None leaves the value unchanged. With no function listed, ``value`` comes back as it is."""
	for path in frappe.get_hooks(hook) or []:
		result = frappe.get_attr(path)(value, *args, **kwargs)
		if result is not None:
			value = result
	return value

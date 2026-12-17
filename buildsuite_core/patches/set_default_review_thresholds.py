import frappe

FIELDS = ("review_rate_tolerance", "review_scope_change_share")


def execute():
	"""Set the two Review thresholds on BuildSuite Core Settings to 5% where they are empty.

	5% is the value api/review.py used as a fixed constant before it became a setting.
	A value an admin has already set is left alone.
	"""
	for fieldname in FIELDS:
		if not frappe.db.get_single_value("BuildSuite Core Settings", fieldname):
			frappe.db.set_single_value("BuildSuite Core Settings", fieldname, 5)

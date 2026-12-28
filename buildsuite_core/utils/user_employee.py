# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Every new desk user gets an Employee, linked to them (Employee > User ID).

User `after_insert`, so it works the same for a user made in BuildSuite Settings and in Desk. The
Employee takes the user's name, email (as the company email), mobile and company; gender and date
of birth come from the user where they have them and stay blank otherwise (they are not invented);
the date of joining is the day the user was created.

No second Employee: if one is already linked to the user (ERPNext's "Create User" on an Employee
links it before the user is saved) nothing is made, and an unlinked Employee with the user's email
is linked rather than duplicated.

The Employee is saved first and linked after, with a direct write. Saving an Employee with a
User ID makes ERPNext save that User again and add self-service User Permissions (their own
Employee and Company). The second save would make any later save of the same User in the request
fail as edited by someone else, and the User Permissions would narrow what the user's persona
sees (see utils/employee_permissions). Linked this way, the user's access stays the persona's.
"""

import frappe
from frappe.utils import getdate, today

EMPLOYEE = "Employee"
SYSTEM_ACCOUNTS = ("Administrator", "Guest")


def create_employee_for_user(doc, method=None) -> None:
	"""User `after_insert`."""
	if doc.name in SYSTEM_ACCOUNTS or doc.user_type != "System User":
		return
	if not frappe.db.table_exists(EMPLOYEE):
		return
	if frappe.db.exists(EMPLOYEE, {"user_id": doc.name}):
		return
	same_email = _employee_with_email(doc.email)
	if same_email:
		if not same_email.user_id:
			frappe.db.set_value(EMPLOYEE, same_email.name, "user_id", doc.name)
		return
	company = _company_for(doc)
	if not company:
		return  # e.g. the setup wizard's first user, made before any company exists

	employee = frappe.new_doc(EMPLOYEE)
	employee.update(
		{
			"first_name": doc.first_name or doc.name,
			"middle_name": doc.middle_name,
			"last_name": doc.last_name,
			"company": company,
			"status": "Active",
			"company_email": doc.email,
			"prefered_contact_email": "Company Email",
			"cell_number": doc.mobile_no or doc.phone,
			"gender": doc.gender,
			"date_of_birth": doc.birth_date,
			"date_of_joining": getdate(doc.creation) if doc.creation else today(),
			"create_user_permission": 0,
		}
	)
	employee.flags.ignore_permissions = True
	employee.flags.ignore_mandatory = True  # gender and date of birth, when the user has none
	employee.insert()
	employee.db_set("user_id", doc.name)


def _employee_with_email(email):
	if not email:
		return None
	for field in ("company_email", "personal_email", "prefered_email"):
		found = frappe.db.get_value(EMPLOYEE, {field: email}, ["name", "user_id"], as_dict=True)
		if found:
			return found
	return None


def _company_for(doc):
	return (
		doc.get("company")
		or frappe.defaults.get_global_default("company")
		or frappe.db.get_single_value("Global Defaults", "default_company")
	)

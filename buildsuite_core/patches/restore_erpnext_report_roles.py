"""Sites that took the ERPNext 16.6x update before migrate kept report roles lost them: ERPNext
changed its Lost Quotations report, and migrate set its roles back to ERPNext's own. The sales
personas get Lost Quotations back and the finance personas General Ledger and Profit and Loss
Statement, where missing. Nothing is removed."""

from buildsuite_core.permissions.setup import (
	LEAD_ROLE_PERMS,
	SALES_REPORTS,
	_add_report_roles,
	add_pf_report_roles,
)


def execute():
	_add_report_roles(SALES_REPORTS, LEAD_ROLE_PERMS)
	add_pf_report_roles()

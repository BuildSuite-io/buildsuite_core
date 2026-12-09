"""Paging and search for the Field app's lists (BuildSuite Field, /field).

Every Field list is read a page at a time and searched on the server, so a search finds a match
anywhere in the list, not only among the rows already loaded. One shape for every list endpoint:

	args      start (0-based), page_length (default PAGE_LENGTH, at most MAX_PAGE_LENGTH),
	          search (optional text)
	returns   {"rows": [...], "has_more": bool, "total": int}

`total` is how many rows match (the search included), so the screen can say "Showing 20 of 134".
"""

import frappe
from frappe.utils import cint

PAGE_LENGTH = 20
MAX_PAGE_LENGTH = 100


def page_args(start=0, page_length=PAGE_LENGTH) -> tuple[int, int]:
	"""(start, page_length), made safe: never negative, never more than MAX_PAGE_LENGTH."""
	start = max(cint(start), 0)
	page_length = cint(page_length) or PAGE_LENGTH
	return start, min(max(page_length, 1), MAX_PAGE_LENGTH)


def search_term(search) -> str:
	return (search or "").strip() if isinstance(search, str) else ""


def like_or_filters(fields, search) -> list | None:
	"""OR filters matching the search text in any of `fields` (None without a search)."""
	term = search_term(search)
	if not term:
		return None
	pattern = f"%{term}%"
	return [[field, "like", pattern] for field in fields]


def count(doctype, filters=None, or_filters=None) -> int:
	"""How many rows the person can see that match, read as the person (frappe.get_list)."""
	rows = frappe.get_list(
		doctype,
		filters=filters or {},
		or_filters=or_filters or None,
		fields=[{"COUNT": "name", "as": "n"}],
	)
	return cint(rows[0].n) if rows else 0


def get_page(
	doctype,
	*,
	fields,
	filters=None,
	search=None,
	search_fields=("name",),
	order_by="creation desc",
	start=0,
	page_length=PAGE_LENGTH,
) -> dict:
	"""One page of a doctype's rows the person can see, searched on the server.

	Reads with frappe.get_list (DocPerms, user permissions and permission query hooks apply, as on
	the web). Asks for one row more than the page to know whether there is another page."""
	start, page_length = page_args(start, page_length)
	or_filters = like_or_filters(search_fields, search)
	rows = frappe.get_list(
		doctype,
		filters=filters or {},
		or_filters=or_filters,
		fields=fields,
		order_by=order_by,
		limit_start=start,
		limit_page_length=page_length + 1,
	)
	return {
		"rows": rows[:page_length],
		"has_more": len(rows) > page_length,
		"total": count(doctype, filters, or_filters),
	}


def page_of(items: list, start=0, page_length=PAGE_LENGTH) -> dict:
	"""The same shape for a list already worked out in Python (sorted and searched by the caller)."""
	start, page_length = page_args(start, page_length)
	return {
		"rows": items[start : start + page_length],
		"has_more": len(items) > start + page_length,
		"total": len(items),
	}

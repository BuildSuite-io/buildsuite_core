# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The BOQ's public Python surface for apps built on Core (SDK 1.8).

Thin, stable wrappers: Core's implementation may move, these names and signatures don't. The
imports are deferred so importing the SDK never loads the BOQ API (and can't form an import
cycle with it)."""


def require_boq_write(boq):
	"""Throw PermissionError unless the session user may write ``boq`` (a BOQ name or doc)."""
	from buildsuite_core.api.boq import require_boq_write as check

	check(boq)


def require_boq_draft(doc):
	"""Throw unless the BOQ ``doc`` is a Draft, the only status whose lines may change."""
	from buildsuite_core.api.boq import require_boq_draft as check

	check(doc)


def get_boq_contract_value(boq):
	"""What a BOQ is worth to the client, as bids and projects read it (see api.boq)."""
	from buildsuite_core.api.boq import get_boq_contract_value as value

	return value(boq)

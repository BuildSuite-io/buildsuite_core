# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Approval kinds in Review from an installed app (SDK 1.15).

Review (and the "needs you" rows of My Work, and the Field app's review summary) lists the
decisions waiting on the signed-in person. An app adds its own document types in its hooks.py:

    buildsuite_review_kinds = ["pioneer.review.kinds"]

Each entry is the dotted path of a function that takes no arguments and returns a list of kinds
(a function, so it can translate its labels and read its settings):

    def kinds():
        return [
            {
                "key": "indent",                      # unique; not one of Core's (mr, stage, ...)
                "doctype": "Pioneer Indent",          # must have an active Workflow
                "label": _("Indents"),                # the kind chip
                "one": _("Indent"),                   # one item ("Indent · IND-0001")
                "fields": ["required_by", "total"],   # optional: extra fields to read
                "title_field": "purpose",             # optional: the item's title (default: the
                                                      # DocType's title field, else the name)
                "by": "requested_by",                 # optional: who raised it (default "owner")
                "route": "/pioneer/indents/{name}",   # optional: its page in the app (default:
                                                      # the generic record view)
                "checks": "pioneer.review.indent_checks",  # optional: fn(doc) -> checks
            },
        ]

    def indent_checks(doc):
        return [{"ok": doc.total < 100000, "text": _("Under the site's spending limit")}]

Only document types governed by an active Frappe Workflow are accepted. Such a kind works like
Core's material requests and stage plans: a record is waiting while it is in a review state of the
workflow (a state with an approve and a reject/send-back transition out of it), the person sees it
when they can read the document type and the workflow lets them take one of those transitions
(role, condition, self-approval), and Approve / Send back run those transitions through the
workflow bridge (send back also comments the reason and gives the requester a to-do).

A kind whose key or document type is already a Review kind, whose document type does not exist or
has no active workflow is left out and logged; it never breaks Review for anyone. Each kind costs
the same queries as Core's workflow kinds, on the same limits: keep `checks` cheap, it runs for
each item on the page.
"""

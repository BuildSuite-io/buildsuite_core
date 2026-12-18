# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

from urllib.parse import urlparse

import frappe
from frappe import _
from frappe.model.document import Document

EXTERNAL_URL = "External URL"


class BuildSuiteWorkspaceShortcut(Document):
	def validate(self):
		self.label = (self.label or "").strip()
		if self.link_type == EXTERNAL_URL:
			self.url = (self.url or "").strip()
			if not is_http_url(self.url):
				frappe.throw(
					_("The URL of shortcut {0} must start with http:// or https://.").format(self.label)
				)
		else:
			self.link_type = "Route"
			self.route = (self.route or "").strip()
			if not self.route.startswith("/") or self.route.startswith("//"):
				frappe.throw(
					_("The route of shortcut {0} must be an in-app path starting with /.").format(self.label)
				)


def is_http_url(value: str | None) -> bool:
	"""An absolute http(s) address with a host: the only external links a shortcut may open."""
	parsed = urlparse((value or "").strip())
	return parsed.scheme in ("http", "https") and bool(parsed.netloc)

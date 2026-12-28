# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Custom Frappe Print Formats for Sales Invoice + Subcontractor Work Order, reproducing the
prototype's document layouts, and seeded as each doctype's DEFAULT so the SPA's server-rendered
print view (ServerPrintDocument → meta.default_print_format) picks them up with no code change.

Jinja templates over `doc`; Frappe prepends the company Letter Head, so these author only the body.
Labels go through `_()`, and the wrapper takes dir="rtl" when the print language is right-to-left
(Frappe's `is_rtl()`, from the language the document is printed in), so an Arabic print reads
right to left with Latin digits.
CSS is scoped under `.bs-print` so it never leaks into the SPA it's injected into. Seeded create-if-missing
on install/migrate, so an admin's edits to a format survive."""

import frappe

MODULE = "BuildSuite Core"

_SHARED_CSS = """
.bs-print { color: #0f172a; font-size: 10pt; line-height: 1.4; }
.bs-print .muted { color: #64748b; }
.bs-print .small { font-size: 8.5pt; }
.bs-print .bold { font-weight: 600; }
.bs-print .r { text-align: end; }
.bs-print .l { text-align: start; }
.bs-print .nums { font-variant-numeric: tabular-nums; }
.bs-print .mono { font-family: monospace; font-size: 9pt; }
.bs-print .bs-label { font-size: 8pt; text-transform: uppercase; letter-spacing: 0.06em; color: #64748b; font-weight: 600; margin-bottom: 2px; }
.bs-print .bs-title-row { display: flex; align-items: flex-start; justify-content: space-between; padding-bottom: 10px; border-bottom: 2px solid #cbd5e1; margin-bottom: 16px; }
.bs-print .bs-doc-title { font-size: 16pt; font-weight: 700; letter-spacing: 0.04em; }
.bs-print .bs-doc-ref { text-align: end; font-size: 9pt; }
.bs-print .bs-marker { font-size: 8pt; font-weight: 700; text-transform: uppercase; letter-spacing: 0.1em; margin-top: 2px; }
.bs-print .bs-marker.draft { color: #b45309; }
.bs-print .bs-marker.cancelled { color: #b91c1c; }
.bs-print table.bs-lines { width: 100%; border-collapse: collapse; margin-bottom: 16px; }
.bs-print table.bs-lines th { font-size: 8pt; text-transform: uppercase; letter-spacing: 0.05em; color: #64748b; padding: 6px 8px; border-top: 1px solid #cbd5e1; border-bottom: 1px solid #cbd5e1; }
.bs-print table.bs-lines td { padding: 6px 8px; border-bottom: 1px solid #e2e8f0; vertical-align: top; }
.bs-print table.bs-lines.bordered { border: 1px solid #e2e8f0; border-radius: 8px; }
.bs-print table.bs-lines.bordered th { background: #f8fafc; border-top: none; }
.bs-print table.bs-lines tfoot td { border-top: 2px solid #cbd5e1; background: #f8fafc; font-weight: 600; padding: 7px 8px; }
.bs-print .foot-label { font-size: 8pt; text-transform: uppercase; letter-spacing: 0.05em; color: #334155; }
.bs-print .bs-totals-wrap { display: flex; justify-content: flex-end; margin-bottom: 24px; }
.bs-print .bs-totals { width: 300px; font-size: 9.5pt; }
.bs-print .bs-totals .row { display: flex; justify-content: space-between; padding: 2px 0; color: #475569; }
.bs-print .bs-totals .row.grand { border-top: 1px solid #cbd5e1; padding-top: 6px; margin-top: 4px; color: #0f172a; font-weight: 600; }
.bs-print .bs-totals .due { color: #b91c1c; font-weight: 600; }
.bs-print .bs-totals .paid { color: #15803d; font-weight: 600; }
.bs-print .bs-terms-text { font-size: 9pt; color: #475569; line-height: 1.5; white-space: pre-line; }
/* Rich text brings its own block tags; pre-line would print every tag boundary as a blank line.
   Terms typed before the editor landed are plain text and keep pre-line, so both print right. */
.bs-print .bs-terms-text.bs-rich { white-space: normal; }
.bs-print .bs-terms-text.bs-rich > :first-child { margin-top: 0; }
.bs-print .bs-terms-text.bs-rich > :last-child { margin-bottom: 0; }
.bs-print .bs-sign { display: grid; grid-template-columns: 1fr 1fr; gap: 48px; margin-top: 8px; }
.bs-print .bs-sign .sig { border-top: 1px solid #94a3b8; padding-top: 6px; margin-top: 36px; font-size: 9pt; color: #475569; }
.bs-print .bs-footer { text-align: center; font-size: 8pt; color: #94a3b8; padding-top: 10px; border-top: 1px solid #e2e8f0; margin-top: 20px; }
/* A priced offer — quotation or tender — leads with the job it is for, so the title
   carries the page and the figures the reader checks first sit in a strip under it. */
.bs-print .bs-offer-title { background: #0f172a; color: #ffffff; padding: 18px 20px; border-radius: 6px 6px 0 0; font-size: 17pt; font-weight: 600; line-height: 1.25; }
.bs-print .bs-offer-title .ref { font-size: 8pt; text-transform: uppercase; letter-spacing: 0.18em; color: rgba(255,255,255,0.7); margin-bottom: 4px; }
.bs-print .bs-strip { display: flex; border: 1px solid #e2e8f0; border-top: none; border-radius: 0 0 6px 6px; margin-bottom: 20px; }
.bs-print .bs-strip > div { flex: 1; padding: 10px 18px; border-right: 1px solid #e2e8f0; }
.bs-print .bs-strip > div:last-child { border-right: none; }
.bs-print .bs-strip .val { font-weight: 600; font-size: 11pt; margin-top: 4px; }
.bs-print .bs-lh { flex: 1; min-width: 0; }
.bs-print .bs-lh > div { border-bottom: none !important; padding-bottom: 0 !important; }
/* Right-to-left prints (Arabic): the wrapper carries dir="rtl" when Frappe's is_rtl() says so, so flex
   and grid rows and the start/end alignments above mirror on their own. Physical sides swap here.
   Digits stay Latin: Frappe formats numbers and dates with 0-9 in every language. */
.bs-print[dir="rtl"] { font-family: "IBM Plex Sans Arabic", "Noto Sans Arabic", "Noto Naskh Arabic", "DejaVu Sans", sans-serif; }
/* Letter spacing pulls Arabic's joined letters apart. */
.bs-print[dir="rtl"], .bs-print[dir="rtl"] * { letter-spacing: normal !important; }
.bs-print[dir="rtl"] span.nums { unicode-bidi: embed; direction: ltr; }
.bs-print[dir="rtl"] .bs-strip > div { border-right: none; border-left: 1px solid #e2e8f0; }
.bs-print[dir="rtl"] .bs-strip > div:last-child { border-left: none; }
.bs-print[dir="rtl"] .bs-terms-list { padding-left: 0; padding-right: 16px; }
.bs-print[dir="rtl"] table.bs-lines td.fill { border-left: none; border-right: 1px solid #e2e8f0; }
.bs-print[dir="rtl"] .bs-terms-text.bs-rich ol, .bs-print[dir="rtl"] .bs-terms-text.bs-rich ul { padding-left: 0; padding-right: 18px; }
"""

_INVOICE_CSS = (
	_SHARED_CSS
	+ """
.bs-print table.bs-lines td.nums { white-space: nowrap; }
.bs-print .bs-meta { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; margin-bottom: 20px; }
.bs-print .bs-meta .bs-name { font-size: 10.5pt; font-weight: 600; }
.bs-print table.bs-kv { width: 100%; font-size: 9pt; }
.bs-print table.bs-kv td { padding: 1px 0; color: #475569; }
.bs-print .bs-terms { margin-bottom: 28px; }
.bs-print .bs-sign .c.r { text-align: end; }
"""
)

_INVOICE_HTML = """
<div class="bs-print"{% if is_rtl() %} dir="rtl"{% endif %}>
  <div class="bs-title-row">
    <div class="bs-lh">{% if letter_head and not no_letterhead %}{{ letter_head }}{% endif %}</div>
    <div class="bs-doc-ref">
      <div class="bs-doc-title">{{ _("TAX INVOICE") }}</div>
      {% if doc.docstatus == 0 %}<div class="bs-marker draft">{{ _("Draft — not posted") }}</div>
      {% elif doc.docstatus == 2 %}<div class="bs-marker cancelled">{{ _("Cancelled") }}</div>{% endif %}
      <div class="bold mono" style="margin-top:4px">{{ doc.name }}</div>
    </div>
  </div>

  <div class="bs-meta">
    <div>
      <div class="bs-label">{{ _("Bill to") }}</div>
      <div class="bs-name"><bdi>{{ doc.customer_name or doc.customer }}</bdi></div>
      {% if doc.contact_display %}<div class="muted small">{{ _("Attn:") }} <bdi>{{ doc.contact_display }}</bdi></div>{% endif %}
      {% if doc.tax_id %}<div class="mono muted">{{ _("GSTIN:") }} {{ doc.tax_id }}</div>{% endif %}
      {% if doc.address_display %}<div class="muted small" style="margin-top:4px; line-height:1.5;">{{ doc.address_display | safe }}</div>{% endif %}
    </div>
    <div>
      <table class="bs-kv">
        <tr><td>{{ _("Invoice no.") }}</td><td class="r mono">{{ doc.name }}</td></tr>
        <tr><td>{{ _("Invoice date") }}</td><td class="r">{{ frappe.utils.formatdate(doc.posting_date) }}</td></tr>
        {% if doc.due_date %}<tr><td>{{ _("Due date") }}</td><td class="r">{{ frappe.utils.formatdate(doc.due_date) }}</td></tr>{% endif %}
        {% if doc.project %}<tr><td>{{ _("Project") }}</td><td class="r"><bdi>{{ frappe.db.get_value("Project", doc.project, "project_name") or doc.project }}</bdi></td></tr>{% endif %}
      </table>
    </div>
  </div>

  <table class="bs-lines">
    <thead><tr><th class="l" style="width:24px">#</th><th class="l">{{ _("Description") }}</th><th class="r" style="width:64px">{{ _("Qty") }}</th><th class="r" style="width:90px">{{ _("Rate") }}</th><th class="r" style="width:110px">{{ _("Amount") }}</th></tr></thead>
    <tbody>
      {% for item in doc.items %}
      <tr>
        <td class="muted">{{ loop.index }}</td>
        <td><bdi>{{ item.item_name or item.description }}</bdi></td>
        <td class="r nums muted">{{ item.get_formatted("qty") }}</td>
        <td class="r nums muted">{{ item.get_formatted("rate") }}</td>
        <td class="r nums">{{ item.get_formatted("amount") }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>

  <div class="bs-totals-wrap">
    <div class="bs-totals">
      <div class="row"><span>{{ _("Net total") }}</span><span class="nums">{{ doc.get_formatted("total") }}</span></div>
      {% if doc.discount_amount and doc.apply_discount_on == "Net Total" %}<div class="row"><span>{{ _("Discount (on net total)") }}</span><span class="nums">&minus; {{ doc.get_formatted("discount_amount") }}</span></div>{% endif %}
      {% if doc.total - doc.net_total > 0.005 %}<div class="row"><span>{{ _("Taxable value") }}</span><span class="nums">{{ doc.get_formatted("net_total") }}</span></div>{% endif %}
      {% for tax in doc.taxes %}<div class="row"><span>{{ tax.account_head.rsplit(" - ", 1)[0] }}{% if tax.rate %} ({{ tax.rate }}%){% endif %}</span><span class="nums">{{ tax.get_formatted("tax_amount") }}</span></div>{% endfor %}
      {% if doc.discount_amount and doc.apply_discount_on == "Grand Total" %}<div class="row"><span>{{ _("Discount (on grand total)") }}</span><span class="nums">&minus; {{ doc.get_formatted("discount_amount") }}</span></div>{% endif %}
      <div class="row grand"><span>{{ _("Invoice total") }}</span><span class="nums">{{ doc.get_formatted("grand_total") }}</span></div>
      {% if doc.docstatus == 1 %}
      <div class="row"><span>{{ _("Received") }}</span><span class="nums">{{ frappe.utils.fmt_money(doc.grand_total - doc.outstanding_amount, currency=doc.currency) }}</span></div>
      <div class="row {{ 'due' if doc.outstanding_amount > 0.01 else 'paid' }}"><span>{{ _("Balance due") }}</span><span class="nums">{{ doc.get_formatted("outstanding_amount") }}</span></div>
      {% endif %}
    </div>
  </div>

  <div class="bs-terms">
    <div class="bs-label">{{ _("Terms") }}</div>
    {% if doc.terms %}<div class="bs-terms-text{{ ' bs-rich' if '<' in (doc.terms or '') else '' }}">{{ doc.terms }}</div>
    {% else %}<div class="bs-terms-text">{{ _("Payment due by {0}. Interest may be charged on overdue amounts as per contract. This is a computer-generated invoice.").format(frappe.utils.formatdate(doc.due_date)) }}</div>{% endif %}
  </div>

  <div class="bs-sign">
    <div class="c"><div class="sig">{{ _("Prepared by") }}</div></div>
    <div class="c r"><div class="sig">{{ _("For {0} — Authorised signatory").format(doc.company) }}</div></div>
  </div>

  <div class="bs-footer">{{ _("Generated {0} using {1}").format(frappe.utils.format_datetime(frappe.utils.now()), '<span class="bold">BuildSuite</span>') }}</div>
</div>
"""

_WO_CSS = (
	_SHARED_CSS
	+ """
.bs-print .bs-parties { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 20px; }
.bs-print .bs-party { border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px; }
.bs-print .bs-party .bs-name { font-size: 10.5pt; font-weight: 600; }
.bs-print .bs-metastrip { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 20px; font-size: 9pt; }
.bs-print .bs-h2 { font-size: 9pt; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em; color: #334155; margin-bottom: 6px; }
.bs-print .bs-h3 { font-size: 9pt; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em; color: #334155; margin-bottom: 6px; }
.bs-print .bs-wo-footer { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin: 16px 0 24px; }
.bs-print .bs-wo-totals { border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px; font-size: 9.5pt; height: fit-content; }
.bs-print .bs-wo-totals .row { display: flex; justify-content: space-between; padding: 3px 0; color: #475569; }
.bs-print .bs-wo-totals .row.grand { border-top: 1px solid #e2e8f0; padding-top: 6px; margin-top: 4px; color: #0f172a; font-weight: 600; }
.bs-print .bs-wo-totals .due { color: #b91c1c; }
.bs-print .bs-terms-list { font-size: 9pt; color: #475569; padding-left: 16px; line-height: 1.5; }
"""
)

_WO_HTML = """
<div class="bs-print"{% if is_rtl() %} dir="rtl"{% endif %}>
  <div class="bs-title-row">
    <div class="bs-lh">{% if letter_head and not no_letterhead %}{{ letter_head }}{% endif %}</div>
    <div class="bs-doc-ref">
      <div class="bs-doc-title">{{ _("WORK ORDER") }}</div>
      <div class="bold mono" style="margin-top:4px">{{ doc.name }}</div>
      <div class="muted">{{ frappe.utils.formatdate(doc.date) }}</div>
    </div>
  </div>

  {% set sub = frappe.db.get_value("Supplier", doc.subcontractor, ["custom_trade", "tax_id", "mobile_no", "email_id"], as_dict=True) or {} %}
  <div class="bs-parties">
    <div class="bs-party">
      <div class="bs-label">{{ _("Issued by") }}</div>
      <div class="bs-name"><bdi>{{ doc.company }}</bdi></div>
    </div>
    <div class="bs-party">
      <div class="bs-label">{{ _("To — Subcontractor") }}</div>
      <div class="bs-name"><bdi>{{ doc.subcontractor_name or doc.subcontractor }}</bdi></div>
      {% if sub.custom_trade %}<div class="muted small" style="margin-top:2px"><bdi>{{ sub.custom_trade }}</bdi></div>{% endif %}
      {% if sub.mobile_no or sub.email_id %}<div class="muted small" style="margin-top:4px">{% if sub.mobile_no %}{{ sub.mobile_no }}{% endif %}{% if sub.mobile_no and sub.email_id %} &middot; {% endif %}{% if sub.email_id %}{{ sub.email_id }}{% endif %}</div>{% endif %}
      {% if sub.tax_id %}<div class="muted small" style="margin-top:2px">{{ _("GSTIN:") }} {{ sub.tax_id }}</div>{% endif %}
    </div>
  </div>

  {% set proj = frappe.db.get_value("Project", doc.project, ["project_name", "customer", "location"], as_dict=True) or {} %}
  <div class="bs-metastrip">
    <div><div class="bs-label">{{ _("Against project") }}</div><div class="bold"><bdi>{{ proj.project_name or doc.project or "—" }}</bdi></div>{% if proj.location %}<div class="muted"><bdi>{{ proj.location }}</bdi></div>{% endif %}</div>
    <div><div class="bs-label">{{ _("Client") }}</div><div class="bold"><bdi>{{ proj.customer or "—" }}</bdi></div></div>
    <div><div class="bs-label">{{ _("Delivery type") }}</div><div class="bold">{{ doc.delivery_type or "—" }}</div></div>
    <div><div class="bs-label">{{ _("Retention") }}</div><div class="bold">{{ doc.retention_percent or 0 }}%</div></div>
  </div>

  {# The money is permission level 1: the site team print the scope and quantities only. #}
  {% set show_rates = doc.has_permlevel_access_to("total_value") %}
  <div class="bs-h2">{{ _("Schedule of values") }}</div>
  <table class="bs-lines bordered">
    <thead><tr><th class="l" style="width:24px">#</th><th class="l">{{ _("Scope of work") }}</th><th class="l">{{ _("Cost code") }}</th><th class="r" style="width:56px">{{ _("Qty") }}</th><th class="l" style="width:56px">{{ _("UOM") }}</th>{% if show_rates %}<th class="r" style="width:90px">{{ _("Rate") }}</th><th class="r" style="width:110px">{{ _("Amount") }}</th>{% endif %}</tr></thead>
    <tbody>
      {% for line in doc.lines %}
      <tr>
        <td class="muted">{{ loop.index }}</td>
        <td><bdi>{{ line.scope }}</bdi></td>
        <td class="muted">{{ line.cost_code_label or "—" }}</td>
        <td class="r nums">{{ line.qty }}</td>
        <td>{{ line.uom }}</td>
        {% if show_rates %}<td class="r nums">{{ line.get_formatted("rate") }}</td>
        <td class="r nums bold">{{ line.get_formatted("amount") }}</td>{% endif %}
      </tr>
      {% endfor %}
    </tbody>
    {% if show_rates %}<tfoot><tr><td colspan="6" class="r foot-label">{{ _("Total order value") }}</td><td class="r nums bold">{{ doc.get_formatted("total_value") }}</td></tr></tfoot>{% endif %}
  </table>

  {% set currency = frappe.db.get_value("Company", doc.company, "default_currency") %}
  {% set retention = (doc.total_value or 0) * (doc.retention_percent or 0) / 100.0 %}
  <div class="bs-wo-footer">
    <div>
      <div class="bs-h3">{{ _("Terms & conditions") }}</div>
      {% if doc.terms %}<div class="bs-terms-text{{ ' bs-rich' if '<' in (doc.terms or '') else '' }}">{{ doc.terms }}</div>
      {% else %}<ul class="bs-terms-list">
        <li>{{ _("Progress billing is measurement-based: certified Measurement Books drive each subcontractor bill.") }}</li>
        <li>{{ _("Retention of {0}% is withheld on each bill, released after completion and defect-liability sign-off.").format(doc.retention_percent or 0) }}</li>
      </ul>{% endif %}
    </div>
    {% if show_rates %}<div class="bs-wo-totals">
      <div class="row"><span>{{ _("Total order value") }}</span><span class="nums">{{ doc.get_formatted("total_value") }}</span></div>
      <div class="row"><span>{{ _("Retention ({0}%)").format(doc.retention_percent or 0) }}</span><span class="nums due">&minus; {{ frappe.utils.fmt_money(retention, currency=currency) }}</span></div>
      <div class="row grand"><span>{{ _("Net of retention") }}</span><span class="nums">{{ frappe.utils.fmt_money((doc.total_value or 0) - retention, currency=currency) }}</span></div>
    </div>{% endif %}
  </div>

  <div class="bs-sign">
    <div class="c"><div class="sig">{{ _("For {0}").format(doc.company) }}</div><div class="muted small">{{ _("Authorised signatory · Date") }}</div></div>
    <div class="c"><div class="sig">{{ _("For {0}").format(doc.subcontractor_name or doc.subcontractor) }}</div><div class="muted small">{{ _("Accepted · Date") }}</div></div>
  </div>

  <div class="bs-footer">{{ doc.name }} &middot; {{ _("Generated {0} using {1}").format(frappe.utils.format_datetime(frappe.utils.now()), '<span class="bold">BuildSuite</span>') }}</div>
</div>
"""

# The customer's copy. It prints `rate` — what they are asked to pay. `price_list_rate` is our
# own cost and must never appear here.
_QUOTATION_HTML = """
<div class="bs-print"{% if is_rtl() %} dir="rtl"{% endif %}>
  <div class="bs-title-row">
    <div class="bs-lh">{% if letter_head and not no_letterhead %}{{ letter_head }}{% endif %}</div>
    <div class="bs-doc-ref">
      <div class="bs-doc-title">{{ _("QUOTATION") }}</div>
      <div class="bold">{{ doc.name }}</div>
      <div class="muted">{{ frappe.utils.formatdate(doc.transaction_date) }}</div>
    </div>
  </div>

  <div class="bs-offer-title"><bdi>{{ doc.title or doc.name }}</bdi></div>
  <div class="bs-strip">
    <div>
      <div class="bs-label">{{ _("For") }}</div>
      <div class="val"><bdi>{{ doc.customer_name or doc.party_name }}</bdi></div>
      {% if doc.tax_id %}<div class="mono muted">{{ doc.tax_id }}</div>{% endif %}
    </div>
    <div>
      <div class="bs-label">{{ _("Dated") }}</div>
      <div class="val">{{ frappe.utils.formatdate(doc.transaction_date) }}</div>
    </div>
    <div>
      <div class="bs-label">{{ _("Valid until") }}</div>
      <div class="val">{{ frappe.utils.formatdate(doc.valid_till) if doc.valid_till else "&mdash;" }}</div>
    </div>
    <div>
      <div class="bs-label">{{ _("Total") }}</div>
      <div class="val">{{ doc.get_formatted("grand_total") }}</div>
    </div>
  </div>

  <div class="bs-label">{{ _("Schedule of prices") }}</div>
  <table class="bs-lines bordered">
    <thead><tr><th class="l" style="width:24px">#</th><th class="l">{{ _("Description") }}</th><th class="r" style="width:64px">{{ _("Qty") }}</th><th class="l" style="width:64px">{{ _("Unit") }}</th><th class="r" style="width:90px">{{ _("Rate") }}</th><th class="r" style="width:110px">{{ _("Amount") }}</th></tr></thead>
    <tbody>
      {% for item in doc.items %}
      <tr>
        <td class="muted">{{ loop.index }}</td>
        <td><bdi>{{ item.item_name or item.description }}</bdi></td>
        <td class="r nums muted">{{ item.get_formatted("qty") }}</td>
        <td class="muted">{{ item.uom or "" }}</td>
        <td class="r nums muted">{{ item.get_formatted("rate") }}</td>
        <td class="r nums">{{ item.get_formatted("amount") }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>

  <div class="bs-totals-wrap">
    <div class="bs-totals">
      <div class="row"><span>{{ _("Price") }}</span><span class="nums">{{ doc.get_formatted("net_total") }}</span></div>
      {% for tax in doc.taxes %}
      <div class="row"><span>{{ tax.description }}</span><span class="nums">{{ tax.get_formatted("tax_amount") }}</span></div>
      {% endfor %}
      <div class="row grand"><span>{{ _("Total") }}</span><span class="nums">{{ doc.get_formatted("grand_total") }}</span></div>
    </div>
  </div>

  {% if doc.terms %}
  <div class="bs-label">{{ _("Terms & conditions") }}</div>
  <div class="bs-terms-text{{ ' bs-rich' if '<' in (doc.terms or '') else '' }}">{{ doc.terms }}</div>
  {% endif %}

  <div class="bs-sign">
    <div class="c"><div class="sig">{{ _("For {0}").format(doc.company) }}</div></div>
    <div class="c"><div class="sig">{{ _("Accepted for {0}").format(doc.customer_name or doc.party_name) }}</div></div>
  </div>

  <div class="bs-footer">{{ _("Generated using {0}").format('<span class="bold">BuildSuite</span>') }}</div>
</div>
"""

# The bid as the issuing body reads it. Lines print `sell_rate` — what we are bidding.
# `rate` is our cost, and `notes` is the internal note; neither leaves the building.
# The letter head is the bidding company's, resolved from `company` by api.printing.
_TENDER_HTML = """
{% set currency = frappe.db.get_value("Company", doc.company, "default_currency") if doc.company else None %}
<div class="bs-print"{% if is_rtl() %} dir="rtl"{% endif %}>
  <div class="bs-title-row">
    <div class="bs-lh">{% if letter_head and not no_letterhead %}{{ letter_head }}{% endif %}</div>
    <div class="bs-doc-ref">
      <div class="bs-doc-title">{{ _("TENDER") }}</div>
      <div class="bold">{{ doc.name }}</div>
      <div class="muted">{{ frappe.utils.formatdate(doc.date_issued) if doc.date_issued else "" }}</div>
    </div>
  </div>

  <div class="bs-offer-title">
    {% if doc.tender_reference %}<div class="ref">{{ doc.tender_reference }}</div>{% endif %}
    <bdi>{{ doc.title or doc.name }}</bdi>
  </div>
  <div class="bs-strip">
    <div>
      <div class="bs-label">{{ _("Submitted to") }}</div>
      <div class="val"><bdi>{{ doc.issuing_body or "&mdash;" }}</bdi></div>
    </div>
    <div>
      <div class="bs-label">{{ _("Submission deadline") }}</div>
      <div class="val">{{ frappe.utils.formatdate(doc.submission_deadline) if doc.submission_deadline else "&mdash;" }}</div>
    </div>
    <div>
      <div class="bs-label">{{ _("Envelope") }}</div>
      <div class="val">{{ doc.envelope_structure or "&mdash;" }}</div>
    </div>
    <div>
      <div class="bs-label">{{ _("Bid total") }}</div>
      <div class="val">{{ doc.get_formatted("bid_value") }}</div>
    </div>
  </div>

  {% for s in doc.preamble_sections %}
    <div class="bs-label">{{ s.heading }}</div>
    <div class="bs-terms-text{{ ' bs-rich' if '<' in (s.text or '') else '' }}" style="margin-bottom:16px;">{{ s.text }}</div>
  {% endfor %}

  <div class="bs-label">{{ _("Schedule of prices") }}</div>
  <table class="bs-lines bordered">
    <thead><tr><th class="l" style="width:24px">#</th><th class="l">{{ _("Description") }}</th><th class="r" style="width:64px">{{ _("Qty") }}</th><th class="l" style="width:64px">{{ _("Unit") }}</th><th class="r" style="width:90px">{{ _("Rate") }}</th><th class="r" style="width:110px">{{ _("Amount") }}</th></tr></thead>
    <tbody>
      {% for item in doc.buildsuite_tenders_items %}
      <tr>
        <td class="muted">{{ loop.index }}</td>
        <td><bdi>{{ item.description }}</bdi></td>
        <td class="r nums muted">{{ item.get_formatted("qty") }}</td>
        <td class="muted">{{ item.unit or "" }}</td>
        <td class="r nums muted">{{ item.get_formatted("sell_rate") }}</td>
        <td class="r nums">{{ item.get_formatted("amount") }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>

  <div class="bs-totals-wrap">
    <div class="bs-totals">
      <div class="row"><span>{{ _("Price") }}</span><span class="nums">{{ doc.get_formatted("bid_before_tax") }}</span></div>
      {% if doc.tax_percent %}<div class="row"><span>{{ _("Tax @ {0}%").format(doc.tax_percent) }}</span><span class="nums">{{ doc.get_formatted("tax_amount") }}</span></div>{% endif %}
      <div class="row grand"><span>{{ _("Bid total") }}</span><span class="nums">{{ doc.get_formatted("bid_value") }}</span></div>
    </div>
  </div>

  {% if doc.emd_amount or doc.performance_guarantee_percent %}
  <div class="bs-label">{{ _("Earnest money and guarantee") }}</div>
  <div class="bs-terms-text" style="margin-bottom:16px;">
    {% if doc.emd_amount %}<div>{{ _("Earnest money deposit:") }} {{ doc.get_formatted("emd_amount") }}{% if doc.emd_instrument %} &mdash; {{ doc.emd_instrument }}{% endif %}{% if doc.emd_valid_until %}, {{ _("valid to {0}").format(frappe.utils.formatdate(doc.emd_valid_until)) }}{% endif %}</div>{% endif %}
    {% if doc.performance_guarantee_percent %}<div>{{ _("Performance guarantee: {0}% of the contract value ({1}), to be furnished on award.").format(doc.performance_guarantee_percent, frappe.utils.fmt_money((doc.bid_before_tax or 0) * (doc.performance_guarantee_percent | float) / 100, currency=currency)) }}</div>{% endif %}
  </div>
  {% endif %}

  {# Numbered: a tender's terms get quoted back by number in correspondence. #}
  {% for s in doc.terms_sections %}
    <div class="bs-label">{{ loop.index }}. {{ s.heading }}</div>
    <div class="bs-terms-text{{ ' bs-rich' if '<' in (s.text or '') else '' }}" style="margin-bottom:16px;">{{ s.text }}</div>
  {% endfor %}

  <div class="bs-sign">
    <div class="c"><div class="sig">{{ _("For {0}").format(doc.company or "") }}</div></div>
    <div class="c"><div class="sig">{{ _("Received for {0}").format(doc.issuing_body or "") }}</div></div>
  </div>

  <div class="bs-footer">{{ _("Generated using {0}").format('<span class="bold">BuildSuite</span>') }}</div>
</div>
"""

# The supplier's copy of a Request for Quotation. One request goes to several suppliers, so the
# copy is addressed to `doc.vendor` (ERPNext's own "the supplier this print is for" field, set by
# api.rfq for the print view and for each email's attachment), else to the first supplier asked.
# It lists what to quote for and leaves the rate and delivery columns for the supplier to fill.
_RFQ_CSS = (
	_WO_CSS
	+ """
.bs-print .bs-metastrip.three { grid-template-columns: repeat(3, 1fr); }
.bs-print .co-lines { font-size: 9pt; color: #475569; line-height: 1.5; margin-top: 4px; }
.bs-print .co-lines .pre { white-space: pre-line; }
.bs-print .bs-subject { font-size: 10.5pt; font-weight: 600; margin-bottom: 4px; }
.bs-print .bs-message { font-size: 9.5pt; color: #334155; white-space: pre-line; line-height: 1.55; margin-bottom: 20px; }
.bs-print table.bs-lines td.fill { border-left: 1px solid #e2e8f0; }
/* A request's terms are a numbered list suppliers answer by number; the page it is shown in resets list markers. */
.bs-print .bs-terms-text.bs-rich ol { list-style: decimal; padding-left: 18px; margin: 0; }
.bs-print .bs-terms-text.bs-rich ul { list-style: disc; padding-left: 18px; margin: 0; }
.bs-print .bs-terms-text.bs-rich li { margin-bottom: 3px; }
"""
)

_RFQ_HTML = """
{% set row = (doc.suppliers | selectattr("supplier", "equalto", doc.vendor) | list | first) if doc.vendor else (doc.suppliers | first) %}
{% set sup = (frappe.db.get_value("Supplier", row.supplier, ["supplier_name", "mobile_no", "tax_id"], as_dict=True) if row else None) or {} %}
{% set proj = (frappe.db.get_value("Project", doc.project, ["project_name", "custom_project_id", "location"], as_dict=True) if doc.project else None) or {} %}
{% set co = (frappe.db.get_value("Company", doc.company, ["custom_letter_head_subtext", "tax_id", "registration_details", "phone_no", "email"], as_dict=True) if doc.company else None) or {} %}
{% set co_text = co.custom_letter_head_subtext or "" %}
{% set contact = (row.custom_contact_person or "") if row else "" %}
{% set msg = (frappe.utils.strip_html(doc.message_for_supplier or "") if "<" in (doc.message_for_supplier or "") else (doc.message_for_supplier or "")).strip() %}
{% set msg_lines = msg.split("\\n") %}
<div class="bs-print"{% if is_rtl() %} dir="rtl"{% endif %}>
  <div class="bs-title-row">
    <div class="bs-lh">{% if letter_head and not no_letterhead %}{{ letter_head }}{% endif %}</div>
    <div class="bs-doc-ref">
      <div class="bs-doc-title">{{ _("REQUEST FOR QUOTATION") }}</div>
      {% if doc.docstatus == 0 %}<div class="bs-marker draft">{{ _("Draft") }}</div>
      {% elif doc.docstatus == 2 %}<div class="bs-marker cancelled">{{ _("Cancelled") }}</div>{% endif %}
      <div class="bold mono" style="margin-top:4px">{{ doc.name }}</div>
      <div class="muted">{{ frappe.utils.formatdate(doc.transaction_date) }}</div>
    </div>
  </div>

  <div class="bs-parties">
    <div class="bs-party">
      <div class="bs-label">{{ _("From") }}</div>
      <div class="bs-name"><bdi>{{ doc.company or "&mdash;" }}</bdi></div>
      <div class="co-lines">
        {% if co_text %}<div class="pre">{{ co_text }}</div>{% endif %}
        {% if co.tax_id and co.tax_id not in co_text %}<div>{{ _("GSTIN / Tax ID:") }} {{ co.tax_id }}</div>{% endif %}
        {% if co.phone_no and co.phone_no not in co_text %}<div>{{ _("Phone:") }} {{ co.phone_no }}</div>{% endif %}
        {% if co.email and co.email not in co_text %}<div>{{ _("Email:") }} {{ co.email }}</div>{% endif %}
      </div>
    </div>
    <div class="bs-party">
      <div class="bs-label">{{ _("To — Supplier") }}</div>
      <div class="bs-name"><bdi>{{ sup.supplier_name or (row.supplier if row else "&mdash;") }}</bdi></div>
      {% if contact %}<div class="muted small" style="margin-top:2px">{{ _("Attn:") }} <bdi>{{ contact }}</bdi></div>{% endif %}
      {% if row and (sup.mobile_no or row.email_id) %}<div class="muted small" style="margin-top:4px">{% if sup.mobile_no %}{{ sup.mobile_no }}{% endif %}{% if sup.mobile_no and row.email_id %} &middot; {% endif %}{% if row.email_id %}{{ row.email_id }}{% endif %}</div>{% endif %}
      {% if sup.tax_id %}<div class="muted small" style="margin-top:2px">{{ _("GSTIN:") }} {{ sup.tax_id }}</div>{% endif %}
    </div>
  </div>

  <div class="bs-metastrip three">
    <div><div class="bs-label">{{ _("Deliver to project") }}</div><div class="bold"><bdi>{{ proj.project_name or doc.project or "&mdash;" }}</bdi></div>{% if proj.custom_project_id or proj.location %}<div class="muted">{{ proj.custom_project_id or "" }}{% if proj.custom_project_id and proj.location %} &middot; {% endif %}{{ proj.location or "" }}</div>{% endif %}</div>
    <div><div class="bs-label">{{ _("Quote by") }}</div><div class="bold">{{ frappe.utils.formatdate(doc.custom_closing_date) if doc.custom_closing_date else "&mdash;" }}</div></div>
    <div><div class="bs-label">{{ _("Material required by") }}</div><div class="bold">{{ frappe.utils.formatdate(doc.schedule_date) if doc.schedule_date else "&mdash;" }}</div></div>
  </div>

  {% if doc.subject %}<div class="bs-subject"><bdi>{{ doc.subject }}</bdi></div>{% endif %}
  {# The copy greets the person it is addressed to, as the email does: a named contact replaces the message's own opening "Dear ..." line. #}
  {% if msg or contact %}<div class="bs-message">{% if contact %}{{ _("Dear {0},").format(contact) }}
{% if msg_lines and msg_lines[0].lower().startswith("dear") %}{{ msg_lines[1:] | join("\\n") }}{% else %}
{{ msg }}{% endif %}{% else %}{{ msg }}{% endif %}</div>{% endif %}

  <div class="bs-h2">{{ _("Items to quote") }}</div>
  <table class="bs-lines bordered">
    <thead><tr><th class="l" style="width:24px">#</th><th class="l">{{ _("Item") }}</th><th class="l">{{ _("Description") }}</th><th class="r" style="width:64px">{{ _("Qty") }}</th><th class="l" style="width:56px">{{ _("UOM") }}</th><th class="r" style="width:90px">{{ _("Your rate") }}</th><th class="r" style="width:90px">{{ _("Delivery") }}</th></tr></thead>
    <tbody>
      {% for line in doc.items %}
      {% set desc = (frappe.utils.strip_html(line.description or "") if "<" in (line.description or "") else (line.description or "")).strip() %}
      <tr>
        <td class="muted">{{ loop.index }}</td>
        <td><bdi>{{ line.item_name or line.item_code }}</bdi></td>
        <td class="muted">{{ desc if desc and desc != line.item_name and desc != line.item_code else "&mdash;" }}</td>
        <td class="r nums">{{ line.get_formatted("qty") }}</td>
        <td>{{ line.uom or "" }}</td>
        <td class="fill"></td>
        <td class="fill"></td>
      </tr>
      {% endfor %}
    </tbody>
  </table>

  {% if doc.terms %}
  <div class="bs-h3">{{ _("Terms & conditions") }}</div>
  <div class="bs-terms-text{{ ' bs-rich' if '<' in (doc.terms or '') else '' }}" style="margin-bottom:24px;">{{ doc.terms }}</div>
  {% endif %}

  <div class="bs-sign">
    <div class="c"><div class="sig">{{ _("For {0}").format(doc.company or "") }}</div><div class="muted small">{{ _("Authorised signatory · Date") }}</div></div>
    <div class="c"><div class="sig">{{ _("For {0}").format(sup.supplier_name or (row.supplier if row else "")) }}</div><div class="muted small">{{ _("Quotation reference · Date") }}</div></div>
  </div>

  <div class="bs-footer">{{ doc.name }} &middot; {{ _("Generated {0} using {1}").format(frappe.utils.format_datetime(frappe.utils.now()), '<span class="bold">BuildSuite</span>') }}</div>
</div>
"""

_CLIENT_BILL_HTML = """
<div class="bs-print"{% if is_rtl() %} dir="rtl"{% endif %}>
  {% set done = doc.status == "Certified" %}
  <div class="bs-title-row">
    <div class="bs-lh">{% if letter_head and not no_letterhead %}{{ letter_head }}{% endif %}</div>
    <div class="bs-doc-ref">
      <div class="bs-doc-title">{{ _(frappe.db.get_single_value("BuildSuite Core Settings", "client_claim_label") or "Progress Claim") }} {{ doc.claim_no }}</div>
      {% if doc.status == "Draft" %}<div class="bs-marker draft">{{ _("Draft") }}</div>{% endif %}
      <div class="bold mono" style="margin-top:4px">{{ doc.name }}</div>
    </div>
  </div>

  <div class="bs-meta">
    <div>
      <div class="bs-label">{{ _("To") }}</div>
      <div class="bs-name"><bdi>{{ frappe.db.get_value("Customer", doc.customer, "customer_name") or "" }}</bdi></div>
    </div>
    <div>
      <table class="bs-kv">
        <tr><td>{{ _("Project") }}</td><td class="r"><bdi>{{ frappe.db.get_value("Project", doc.project, "project_name") or doc.project }}</bdi></td></tr>
        <tr><td>{{ _("Work done up to") }}</td><td class="r">{{ frappe.utils.formatdate(doc.period_to) }}</td></tr>
        {% if done %}<tr><td>{{ _("Certified on") }}</td><td class="r">{{ frappe.utils.formatdate(doc.certified_on) }}</td></tr>
        {% if doc.certificate_ref %}<tr><td>{{ _("Certificate") }}</td><td class="r"><bdi>{{ doc.certificate_ref }}</bdi></td></tr>{% endif %}{% endif %}
      </table>
    </div>
  </div>

  {# Our cost and margin are never on this page: the client reads it. #}
  <table class="bs-lines">
    <thead><tr>
      <th class="l">{{ _("Code") }}</th><th class="l">{{ _("Description") }}</th><th class="r">{{ _("Contract") }}</th><th class="r">{{ _("Rate") }}</th>
      <th class="r">{{ _("Certified before") }}</th><th class="r">{{ _("Done to date") }}</th><th class="r">{{ _("This period") }}</th><th class="r">{{ _("Amount") }}</th>
      {% if done %}<th class="r">{{ _("Certified") }}</th>{% endif %}
    </tr></thead>
    <tbody>
      {% for line in doc.lines %}
      {% macro qty(value) %}{% if line.valuation == "Percent" and line.contract_qty %}{{ frappe.utils.fmt_money(value / line.contract_qty * 100, precision=2) }}%{% else %}{{ frappe.utils.fmt_money(value, precision=3) }}{% endif %}{% endmacro %}
      <tr>
        <td class="mono">{{ line.code }}</td>
        <td><bdi>{{ line.description }}</bdi>
          {% for m in doc.measurements if m.code == line.code %}<div class="muted small"><bdi>{{ m.description or "" }}</bdi> {{ [m.nos, m.length, m.breadth, m.depth] | select | join(" x ") }} = {{ m.get_formatted("quantity") }}</div>{% endfor %}
          {% if line.reason %}<div class="muted small">{{ _("Reason:") }} <bdi>{{ line.reason }}</bdi></div>{% endif %}
        </td>
        <td class="r nums muted">{{ frappe.utils.fmt_money(line.contract_qty, precision=3) }} {{ _(line.uom or "") }}</td>
        <td class="r nums muted">{{ line.get_formatted("rate") }}</td>
        <td class="r nums muted">{{ qty(line.previous_qty) }}</td>
        <td class="r nums">{{ qty(line.claimed_qty_to_date) }}</td>
        <td class="r nums">{{ qty(line.this_period_qty) }}</td>
        <td class="r nums">{{ line.get_formatted("this_period_amount") }}</td>
        {% if done %}<td class="r nums">{{ line.get_formatted("certified_amount") }}</td>{% endif %}
      </tr>
      {% endfor %}
    </tbody>
  </table>

  <div class="bs-totals-wrap">
    <div class="bs-totals">
      <div class="row"><span>{{ _("Claimed this period") }}</span><span class="nums">{{ doc.get_formatted("gross") }}</span></div>
      {% if done %}<div class="row"><span>{{ _("Certified this period") }}</span><span class="nums">{{ doc.get_formatted("certified_gross") }}</span></div>{% endif %}
      {% if doc.stage_share_percent %}<div class="row"><span>{{ _("Billed as payment stages") }} ({{ "%g" | format(frappe.utils.flt(doc.stage_share_percent, 2)) }}%)</span><span class="nums">&minus; {{ doc.get_formatted("certified_stage_deduction" if done else "stage_deduction") }}</span></div>{% endif %}
      {% if doc.retention_percent %}<div class="row"><span>{{ _("Retention") }} ({{ "%g" | format(doc.retention_percent) }}%)</span><span class="nums">&minus; {{ doc.get_formatted("certified_retention" if done else "retention_amount") }}</span></div>{% endif %}
      <div class="row grand"><span>{{ _("Payable, before tax") }}</span><span class="nums">{{ doc.get_formatted("certified_net" if done else "net_claimable") }}</span></div>
    </div>
  </div>
  {% if doc.remarks %}<div class="bs-terms"><div class="bs-label">{{ _("Remarks") }}</div><div class="bs-terms-text"><bdi>{{ doc.remarks }}</bdi></div></div>{% endif %}

  <div class="bs-sign">
    <div class="c"><div class="sig">{{ _("For {0}").format(doc.company) }}</div></div>
    <div class="c r"><div class="sig">{{ _("Certified by") }}</div></div>
  </div>
</div>
"""

_FORMATS = (
	{
		"name": "BuildSuite Request for Quotation",
		"doc_type": "Request for Quotation",
		"html": _RFQ_HTML,
		"css": _RFQ_CSS,
	},
	{
		"name": "BuildSuite Tax Invoice",
		"doc_type": "Sales Invoice",
		"html": _INVOICE_HTML,
		"css": _INVOICE_CSS,
	},
	{
		"name": "BuildSuite Work Order",
		"doc_type": "Subcontractor Work Order",
		"html": _WO_HTML,
		"css": _WO_CSS,
	},
	{
		"name": "BuildSuite Claim to Client",
		"doc_type": "Client Bill",
		"html": _CLIENT_BILL_HTML,
		"css": _INVOICE_CSS,
	},
	{"name": "BuildSuite Quotation", "doc_type": "Quotation", "html": _QUOTATION_HTML, "css": _SHARED_CSS},
	{"name": "BuildSuite Tender", "doc_type": "BuildSuite Tenders", "html": _TENDER_HTML, "css": _SHARED_CSS},
)


def seed_print_formats():
	"""Create each custom print format that is missing and make it its doctype's default_print_format.

	Create-if-missing: a format that already exists is left exactly as it is, so an admin's edits
	to its layout, and their choice of default print format, survive every migrate. Shipping a new
	layout to existing sites is a patch's job, not this seed's."""
	for pf in _FORMATS:
		if not frappe.db.exists("DocType", pf["doc_type"]):
			continue
		if frappe.db.exists("Print Format", pf["name"]):
			continue
		doc = frappe.new_doc("Print Format")
		doc.name = pf["name"]
		doc.update(
			{
				"doc_type": pf["doc_type"],
				"module": MODULE,
				"print_format_type": "Jinja",
				"custom_format": 1,
				"standard": "No",
				"disabled": 0,
				"html": pf["html"],
				"css": pf["css"],
			}
		)
		doc.flags.ignore_permissions = True
		doc.save()
		# Default for the doctype so ServerPrintDocument (meta.default_print_format) uses it. Set
		# only now, when the format is first created, so a later admin choice is never undone.
		frappe.make_property_setter(
			{
				"doctype": pf["doc_type"],
				"doctype_or_field": "DocType",
				"property": "default_print_format",
				"value": pf["name"],
				"property_type": "Data",
			},
			is_system_generated=True,
		)

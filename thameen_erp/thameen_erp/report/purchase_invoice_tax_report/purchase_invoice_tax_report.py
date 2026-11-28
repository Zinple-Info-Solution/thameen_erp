"""Every submitted Purchase Invoice that is a normal purchase (not a
return/debit note -- those are covered separately by the Debit Note Taxes
Report), with its VAT breakdown. Built for quarterly VAT return preparation
alongside the Debit Note Taxes Report."""

import frappe
from frappe import _

DOCSTATUS_LABEL = {0: _("Draft"), 1: _("Submitted"), 2: _("Cancelled")}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return get_columns(), get_data(filters)


def get_data(filters):
	conditions = ["pi.is_return = 0", "pi.docstatus = 1"]
	values = {}
	if filters.get("company"):
		conditions.append("pi.company = %(company)s")
		values["company"] = filters.company
	if filters.get("supplier"):
		conditions.append("pi.supplier = %(supplier)s")
		values["supplier"] = filters.supplier
	if filters.get("from_date"):
		conditions.append("pi.posting_date >= %(from_date)s")
		values["from_date"] = filters.from_date
	if filters.get("to_date"):
		conditions.append("pi.posting_date <= %(to_date)s")
		values["to_date"] = filters.to_date

	rows = frappe.db.sql(
		f"""
		select
		    pi.name as purchase_invoice,
		    pi.posting_date,
		    pi.supplier,
		    pi.docstatus as pi_docstatus,
		    pi.net_total as taxable_amount,
		    pi.total_taxes_and_charges as vat_amount,
		    pi.grand_total as total_amount
		from `tabPurchase Invoice` pi
		where {" and ".join(conditions)}
		order by pi.posting_date desc, pi.name desc
		""",
		values,
		as_dict=True,
	)

	for row in rows:
		row["status"] = DOCSTATUS_LABEL.get(row.pop("pi_docstatus"), "")
	return rows


def get_columns():
	return [
		{"label": _("Purchase Invoice"), "fieldname": "purchase_invoice", "fieldtype": "Link", "options": "Purchase Invoice", "width": 140},
		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("Supplier"), "fieldname": "supplier", "fieldtype": "Link", "options": "Supplier", "width": 180},
		{"label": _("Taxable Amount"), "fieldname": "taxable_amount", "fieldtype": "Currency", "width": 130},
		{"label": _("VAT Amount"), "fieldname": "vat_amount", "fieldtype": "Currency", "width": 120},
		{"label": _("Total Amount"), "fieldname": "total_amount", "fieldtype": "Currency", "width": 130},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 100},
	]

"""Every submitted Sales Invoice that is a normal sale (not a return/credit
note -- those are covered separately by the Credit Note Taxes Report), with
its VAT breakdown. Built for quarterly VAT return preparation alongside the
Credit Note Taxes Report."""

import frappe
from frappe import _

DOCSTATUS_LABEL = {0: _("Draft"), 1: _("Submitted"), 2: _("Cancelled")}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return get_columns(), get_data(filters)


def get_data(filters):
	conditions = ["si.is_return = 0", "si.docstatus = 1"]
	values = {}
	if filters.get("company"):
		conditions.append("si.company = %(company)s")
		values["company"] = filters.company
	if filters.get("customer"):
		conditions.append("si.customer = %(customer)s")
		values["customer"] = filters.customer
	if filters.get("from_date"):
		conditions.append("si.posting_date >= %(from_date)s")
		values["from_date"] = filters.from_date
	if filters.get("to_date"):
		conditions.append("si.posting_date <= %(to_date)s")
		values["to_date"] = filters.to_date

	rows = frappe.db.sql(
		f"""
		select
		    si.name as sales_invoice,
		    si.posting_date,
		    si.customer,
		    si.docstatus as si_docstatus,
		    si.net_total as taxable_amount,
		    si.total_taxes_and_charges as vat_amount,
		    si.grand_total as total_amount
		from `tabSales Invoice` si
		where {" and ".join(conditions)}
		order by si.posting_date desc, si.name desc
		""",
		values,
		as_dict=True,
	)

	for row in rows:
		row["status"] = DOCSTATUS_LABEL.get(row.pop("si_docstatus"), "")
	return rows


def get_columns():
	return [
		{"label": _("Sales Invoice"), "fieldname": "sales_invoice", "fieldtype": "Link", "options": "Sales Invoice", "width": 140},
		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 180},
		{"label": _("Taxable Amount"), "fieldname": "taxable_amount", "fieldtype": "Currency", "width": 130},
		{"label": _("VAT Amount"), "fieldname": "vat_amount", "fieldtype": "Currency", "width": 120},
		{"label": _("Total Amount"), "fieldname": "total_amount", "fieldtype": "Currency", "width": 130},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 100},
	]

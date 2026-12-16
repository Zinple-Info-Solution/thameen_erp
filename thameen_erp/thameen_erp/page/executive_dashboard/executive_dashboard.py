"""Server-side data for the Executive Dashboard.

One whitelisted method returns every KPI the owner needs plus a
pre-filtered drill-down link into the real report behind each one. No new
numbers are invented here -- everything is read straight off Sales
Invoice, Purchase Invoice, Delivery Trip, Vehicle, Supplier Credit Note and
GL Entry, the same tables the standard reports already use.
"""

from urllib.parse import quote

import frappe
from frappe.utils import flt, get_first_day, getdate, nowdate

from thameen_erp.thameen_erp.report.rebate_report.rebate_report import execute as rebate_execute


@frappe.whitelist()
def get_dashboard_data(company=None, from_date=None, to_date=None):
	frappe.has_permission("Sales Invoice", "read", throw=True)

	company = company or frappe.defaults.get_user_default("Company")
	to_date = getdate(to_date or nowdate())
	from_date = getdate(from_date or get_first_day(to_date))

	return {
		"filters": {"company": company, "from_date": str(from_date), "to_date": str(to_date)},
		"sales": get_sales(company, from_date, to_date),
		"purchase": get_purchase(company, from_date, to_date),
		"inventory": get_inventory(company, to_date),
		"vehicle_status": get_vehicle_status(company),
		"trips": get_trips(company, from_date, to_date),
		"rebates": get_rebates(company, from_date, to_date),
		"balances": get_balances(company, to_date),
		"bank_cash": get_bank_cash(company, to_date),
		"monthly": get_monthly_trend(company, from_date, to_date),
	}


def report_link(report, **params):
	parts = "&".join(f"{k}={quote(str(v))}" for k, v in params.items() if v not in (None, ""))
	return f"/app/query-report/{quote(report)}?{parts}"


def get_sales(company, from_date, to_date):
	row = frappe.db.sql(
		"""
		select ifnull(sum(base_grand_total), 0) as invoiced,
		       ifnull(sum(outstanding_amount), 0) as outstanding
		from `tabSales Invoice`
		where docstatus = 1 and company = %(company)s
		  and posting_date between %(from_date)s and %(to_date)s
		""",
		{"company": company, "from_date": from_date, "to_date": to_date},
		as_dict=True,
	)[0]
	return {
		"invoiced": flt(row.invoiced),
		"outstanding": flt(row.outstanding),
		"report_link": report_link(
			"Sales Register", company=company, from_date=from_date, to_date=to_date
		),
	}


def get_purchase(company, from_date, to_date):
	row = frappe.db.sql(
		"""
		select ifnull(sum(base_grand_total), 0) as invoiced,
		       ifnull(sum(outstanding_amount), 0) as outstanding
		from `tabPurchase Invoice`
		where docstatus = 1 and company = %(company)s
		  and posting_date between %(from_date)s and %(to_date)s
		""",
		{"company": company, "from_date": from_date, "to_date": to_date},
		as_dict=True,
	)[0]
	return {
		"invoiced": flt(row.invoiced),
		"outstanding": flt(row.outstanding),
		"report_link": report_link(
			"Purchase Register", company=company, from_date=from_date, to_date=to_date
		),
	}


def get_inventory(company, to_date):
	vehicle_warehouses = set(
		frappe.get_all(
			"Vehicle",
			filters={"custom_company": company, "custom_vehicle_warehouse": ["is", "set"]},
			pluck="custom_vehicle_warehouse",
		)
	)

	rows = frappe.db.sql(
		"""
		select b.warehouse, ifnull(sum(b.actual_qty), 0) as qty, ifnull(sum(b.stock_value), 0) as value
		from `tabBin` b
		inner join `tabWarehouse` w on w.name = b.warehouse
		where w.company = %(company)s
		group by b.warehouse
		""",
		{"company": company},
		as_dict=True,
	)

	yard = {"qty": 0.0, "value": 0.0}
	on_vehicles = {"qty": 0.0, "value": 0.0}
	for r in rows:
		bucket = on_vehicles if r.warehouse in vehicle_warehouses else yard
		bucket["qty"] += flt(r.qty)
		bucket["value"] += flt(r.value)

	return {
		"yard_qty": yard["qty"],
		"yard_value": yard["value"],
		"vehicle_qty": on_vehicles["qty"],
		"vehicle_value": on_vehicles["value"],
		"report_link": report_link("Stock Balance", company=company, to_date=to_date),
	}


def get_vehicle_status(company):
	rows = frappe.get_all(
		"Vehicle",
		filters={"custom_company": company} if company else {},
		fields=["custom_status as status"],
	)
	counts = {}
	for r in rows:
		key = r.status or "Unspecified"
		counts[key] = counts.get(key, 0) + 1
	return {
		"counts": counts,
		"total": len(rows),
		"report_link": report_link("Vehicle Status Report", company=company),
	}


def get_trips(company, from_date, to_date):
	row = frappe.db.sql(
		"""
		select count(name) as total,
		       sum(case when status = 'Completed' then 1 else 0 end) as completed,
		       sum(case when status = 'In Transit' then 1 else 0 end) as in_transit,
		       sum(case when status in ('Delivered', 'POD Pending') and ifnull(custom_pod_received, 0) = 0
		                then 1 else 0 end) as pod_pending
		from `tabDelivery Trip`
		where docstatus = 1 and company = %(company)s
		  and departure_time between %(from_date)s and %(to_date)s
		""",
		{"company": company, "from_date": from_date, "to_date": to_date},
		as_dict=True,
	)[0]
	return {
		"total": flt(row.total),
		"completed": flt(row.completed),
		"in_transit": flt(row.in_transit),
		"pod_pending": flt(row.pod_pending),
		"report_link": report_link(
			"Trip Cost Report", company=company, from_date=from_date, to_date=to_date
		),
	}


def get_rebates(company, from_date, to_date):
	_, rows, *_rest = rebate_execute(
		frappe._dict({"company": company, "from_date": from_date, "to_date": to_date})
	)
	rebate_due = sum(flt(r["rebate_due"]) for r in rows)
	outstanding = sum(flt(r["outstanding"]) for r in rows)
	credit_notes = frappe.db.count(
		"Supplier Credit Note",
		{
			"docstatus": 1,
			"company": company,
			"credit_note_date": ["between", [from_date, to_date]],
		},
	)
	return {
		"rebate_due": rebate_due,
		"outstanding": outstanding,
		"credit_notes": credit_notes,
		"report_link": report_link(
			"Rebate Report", company=company, from_date=from_date, to_date=to_date
		),
	}


def get_balances(company, to_date):
	receivable = flt(
		frappe.db.sql(
			"""select ifnull(sum(outstanding_amount), 0) from `tabSales Invoice`
			   where docstatus = 1 and company = %(company)s and posting_date <= %(to_date)s""",
			{"company": company, "to_date": to_date},
		)[0][0]
	)
	payable = flt(
		frappe.db.sql(
			"""select ifnull(sum(outstanding_amount), 0) from `tabPurchase Invoice`
			   where docstatus = 1 and company = %(company)s and posting_date <= %(to_date)s""",
			{"company": company, "to_date": to_date},
		)[0][0]
	)
	return {
		"receivable": receivable,
		"payable": payable,
		"receivable_link": report_link("Accounts Receivable", company=company, report_date=to_date),
		"payable_link": report_link("Accounts Payable", company=company, report_date=to_date),
	}


def get_monthly_trend(company, from_date, to_date):
	sales = frappe.db.sql(
		"""
		select date_format(posting_date, '%%Y-%%m') as month, sum(base_grand_total) as total
		from `tabSales Invoice`
		where docstatus = 1 and company = %(company)s and posting_date between %(from_date)s and %(to_date)s
		group by month
		""",
		{"company": company, "from_date": from_date, "to_date": to_date},
		as_dict=True,
	)
	purchase = frappe.db.sql(
		"""
		select date_format(posting_date, '%%Y-%%m') as month, sum(base_grand_total) as total
		from `tabPurchase Invoice`
		where docstatus = 1 and company = %(company)s and posting_date between %(from_date)s and %(to_date)s
		group by month
		""",
		{"company": company, "from_date": from_date, "to_date": to_date},
		as_dict=True,
	)
	sales_by_month = {r.month: flt(r.total) for r in sales}
	purchase_by_month = {r.month: flt(r.total) for r in purchase}
	months = sorted(set(sales_by_month) | set(purchase_by_month))
	return [
		{"month": m, "sales": sales_by_month.get(m, 0), "purchase": purchase_by_month.get(m, 0)}
		for m in months
	]


def get_bank_cash(company, to_date):
	balance = flt(
		frappe.db.sql(
			"""
			select ifnull(sum(gle.debit) - sum(gle.credit), 0)
			from `tabGL Entry` gle
			inner join `tabAccount` acc on acc.name = gle.account
			where gle.is_cancelled = 0 and gle.company = %(company)s
			  and gle.posting_date <= %(to_date)s
			  and acc.account_type in ('Bank', 'Cash')
			""",
			{"company": company, "to_date": to_date},
		)[0][0]
	)
	return {
		"balance": balance,
		"report_link": report_link("General Ledger", company=company, to_date=to_date),
	}

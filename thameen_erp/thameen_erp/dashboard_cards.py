"""Backing methods for the Number Cards on the Executive Dashboard workspace.

Only the KPIs that can't be expressed as a plain doctype aggregate live
here -- inventory split by yard vs. vehicle warehouse, and the combined
Bank + Cash balance. Everything else is a native "Document Type" or
"Report" Number Card and needs no code at all.
"""

import frappe
from frappe.utils import flt, nowdate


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
	}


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
	return {"balance": balance}


@frappe.whitelist()
def card_yard_qty(filters=None):
	"""Custom Number Card: cement qty sitting in yard warehouses right now."""
	frappe.has_permission("Vehicle", "read", throw=True)
	company = frappe.defaults.get_user_default("Company")
	return {"value": get_inventory(company, nowdate())["yard_qty"]}


@frappe.whitelist()
def card_vehicle_qty(filters=None):
	"""Custom Number Card: cement qty currently loaded on vehicles."""
	frappe.has_permission("Vehicle", "read", throw=True)
	company = frappe.defaults.get_user_default("Company")
	return {"value": get_inventory(company, nowdate())["vehicle_qty"]}


@frappe.whitelist()
def card_bank_cash(filters=None):
	"""Custom Number Card: combined Bank + Cash account balance."""
	frappe.has_permission("GL Entry", "read", throw=True)
	company = frappe.defaults.get_user_default("Company")
	return {"value": get_bank_cash(company, nowdate())["balance"]}

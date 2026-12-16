"""Fleet-wide snapshot: every vehicle's status, driver, load and the next
expiring document, in one place — the detail view behind the Executive
Dashboard's Vehicle Status tile."""

import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return get_columns(), get_data(filters)


def get_data(filters):
	conditions = ["1=1"]
	values = {}
	if filters.get("company"):
		conditions.append("v.custom_company = %(company)s")
		values["company"] = filters.company
	if filters.get("status"):
		conditions.append("v.custom_status = %(status)s")
		values["status"] = filters.status
	if filters.get("vehicle_type"):
		conditions.append("v.custom_vehicle_type = %(vehicle_type)s")
		values["vehicle_type"] = filters.vehicle_type

	vehicles = frappe.db.sql(
		f"""
		select v.name as vehicle, v.custom_status as status, v.custom_vehicle_type as vehicle_type,
		       v.custom_assigned_driver as driver, d.full_name as driver_name,
		       v.custom_capacity as capacity, v.custom_committed_qty as committed_qty,
		       v.custom_on_truck_qty as on_truck_qty, v.custom_available_qty as available_qty,
		       v.custom_registration_expiry as registration_expiry
		from `tabVehicle` v
		left join `tabDriver` d on d.name = v.custom_assigned_driver
		where {" and ".join(conditions)}
		order by v.name
		""",
		values,
		as_dict=True,
	)
	if not vehicles:
		return []

	names = [v.vehicle for v in vehicles]
	doc_expiry = get_nearest_document_expiry(names)
	last_trip = get_last_trip(names)

	for v in vehicles:
		v.capacity = flt(v.capacity)
		v.committed_qty = flt(v.committed_qty)
		v.on_truck_qty = flt(v.on_truck_qty)
		v.available_qty = flt(v.available_qty)
		expiry = doc_expiry.get(v.vehicle)
		v.nearest_document_expiry = expiry.expiry_date if expiry else None
		v.document_status = expiry.status if expiry else None
		trip = last_trip.get(v.vehicle)
		v.last_trip_date = trip.departure_time if trip else None
		v.last_trip_status = trip.status if trip else None

	return vehicles


def get_nearest_document_expiry(vehicles):
	rows = frappe.get_all(
		"Vehicle Document",
		filters={"vehicle": ["in", vehicles], "status": ["in", ["Expiring Soon", "Expired"]]},
		fields=["vehicle", "expiry_date", "status"],
		order_by="expiry_date asc",
	)
	out = {}
	for r in rows:
		out.setdefault(r.vehicle, r)
	return out


def get_last_trip(vehicles):
	rows = frappe.db.sql(
		"""
		select vehicle, departure_time, status
		from `tabDelivery Trip`
		where docstatus = 1 and vehicle in %(vehicles)s
		order by departure_time desc
		""",
		{"vehicles": vehicles},
		as_dict=True,
	)
	out = {}
	for r in rows:
		out.setdefault(r.vehicle, r)
	return out


def get_columns():
	return [
		{"label": _("Vehicle"), "fieldname": "vehicle", "fieldtype": "Link", "options": "Vehicle", "width": 120},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 110},
		{"label": _("Vehicle Type"), "fieldname": "vehicle_type", "fieldtype": "Data", "width": 130},
		{"label": _("Driver"), "fieldname": "driver", "fieldtype": "Link", "options": "Driver", "width": 110},
		{"label": _("Driver Name"), "fieldname": "driver_name", "fieldtype": "Data", "width": 140},
		{"label": _("Capacity"), "fieldname": "capacity", "fieldtype": "Float", "width": 90},
		{"label": _("Committed Qty"), "fieldname": "committed_qty", "fieldtype": "Float", "width": 110},
		{"label": _("On Truck Qty"), "fieldname": "on_truck_qty", "fieldtype": "Float", "width": 110},
		{"label": _("Available Qty"), "fieldname": "available_qty", "fieldtype": "Float", "width": 110},
		{"label": _("Registration Expiry"), "fieldname": "registration_expiry", "fieldtype": "Date", "width": 130},
		{"label": _("Nearest Document Expiry"), "fieldname": "nearest_document_expiry", "fieldtype": "Date", "width": 150},
		{"label": _("Document Status"), "fieldname": "document_status", "fieldtype": "Data", "width": 110},
		{"label": _("Last Trip Date"), "fieldname": "last_trip_date", "fieldtype": "Datetime", "width": 150},
		{"label": _("Last Trip Status"), "fieldname": "last_trip_status", "fieldtype": "Data", "width": 110},
	]

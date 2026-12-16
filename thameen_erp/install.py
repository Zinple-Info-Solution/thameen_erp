"""
Thameen ERP – installation / migration routines.

Everything here is idempotent. It is called on `after_install` and again on
every `after_migrate`, so it is safe to re-run. We deliberately use
`create_custom_fields(..., update=True)` instead of deleting + recreating,
because deletion drops the underlying column and loses data.
"""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

EXPENSE_TYPES = "\n".join(
	[
		"",
		"Fuel",
		"Maintenance",
		"Spare Parts",
		"Tyres",
		"Oil Change",
		"Battery",
		"Repair",
		"Insurance",
		"Driver Allowance",
		"Parking",
		"Toll",
		"Fines",
		"Registration / Permit",
		"External Transport Hire",
		"Miscellaneous",
	]
)

VEHICLE_STATUS = "\n".join(
	["Available", "Assigned", "On Trip", "Under Maintenance", "Out of Service"]
)

# A trip is one of four journeys. Kept in sync with ROUTE_MAP in
# thameen_erp.overrides.delivery_trip — change both together.
TRIP_ROUTES = [
	"",
	"Warehouse to Customer",
	"Supplier to Customer",
	"Supplier to Warehouse",
	"Supplier to Decide After Loading",
	# An empty truck going TO a supplier to collect a Purchase Order, not
	# carrying anything from one — the reverse leg of "Supplier to
	# Warehouse". Its own short status lifecycle (see PICKUP_ROUTE in
	# overrides.delivery_trip) reflects that: no Loading step, because
	# nothing was ever in a yard to load.
	"Warehouse to Supplier",
]

# Dispatch reads top to bottom: the route decision first, then who's
# carrying it, then when, then what — everything a dispatcher never opens
# (odometer, distance, cost center, the old geocoded-stop table) sinks to
# the tail. Every fieldname the doctype has — standard and custom alike —
# must appear here exactly once; nothing is added or removed, only moved.
DELIVERY_TRIP_FIELD_ORDER = [
	"naming_series", "company", "column_break_2", "email_notification_sent",
	"custom_trip_section", "custom_trip_route", "custom_sales_order", "custom_delivery_location",
	"custom_trip_col_break", "custom_supplier", "custom_purchase_order", "custom_purchase_receipt",
	"custom_follow_on_trip",
	"custom_target_warehouse",
	"section_break_3", "vehicle", "custom_vehicle_warehouse",
	"driver", "driver_name", "driver_email", "driver_address",
	"column_break_4", "departure_time", "custom_trip_type", "custom_external_transporter", "employee",
	"custom_items_section", "custom_trip_items",
	"custom_pod_section", "custom_pod_documents", "custom_pod_received",
	"section_break_15", "status", "cb_more_info", "amended_from",
	# Hidden fields below — order is irrelevant to what renders, kept
	# grouped by topic purely so the list itself stays readable.
	"custom_loading_warehouse", "custom_item", "custom_planned_qty", "custom_delivered_qty",
	"custom_supply_source", "custom_destination_type", "custom_trip_source",
	"custom_supplier_warehouse", "custom_customer_warehouse",
	"custom_trip_start", "custom_trip_end", "custom_trip_duration_hours",
	"custom_starting_odometer", "custom_ending_odometer",
	"custom_transportation_cost", "custom_transportation_item", "custom_cost_center",
	"total_distance", "uom",
	"delivery_service_stops", "delivery_stops",
	"calculate_arrival_time", "optimize_route",
]

CREDIT_NOTE_STATUS = "\n".join(
	[
		"Not Applicable",
		"Expected",
		"Partially Received",
		"Fully Received",
		"Received Above Expected",
		"Cancelled",
	]
)


def after_install():
	install_customisations()
	create_roles()
	grant_executive_viewer_permissions()
	create_workflow()
	rebuild_vehicle_loads()


def after_migrate():
	install_customisations()
	create_roles()
	grant_executive_viewer_permissions()
	create_workflow()
	rebuild_vehicle_loads()


def rebuild_vehicle_loads():
	"""Recount Committed / Available on every truck.

	Runs on install and on every migrate so the figures are right from the
	first page load, including on sites whose trips predate these fields.
	"""
	from thameen_erp.overrides.vehicle_load import refresh_vehicle_load

	for name in frappe.get_all("Vehicle", pluck="name"):
		try:
			refresh_vehicle_load(name)
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"Vehicle load rebuild: {name}")


# ---------------------------------------------------------------------------
# Custom fields
# ---------------------------------------------------------------------------


def get_custom_fields() -> dict:
	"""Single source of truth for every custom field this app adds."""

	vehicle_expense_block = [
		{
			"fieldname": "custom_fleet_section",
			"label": "Fleet Cost Allocation",
			"fieldtype": "Section Break",
			"insert_after": "company",
			"collapsible": 1,
		},
		{
			"fieldname": "custom_vehicle",
			"label": "Vehicle",
			"fieldtype": "Link",
			"options": "Vehicle",
			"insert_after": "custom_fleet_section",
		},
		{
			"fieldname": "custom_expense_type",
			"label": "Fleet Expense Type",
			"fieldtype": "Select",
			"options": EXPENSE_TYPES,
			"insert_after": "custom_vehicle",
		},
		{
			"fieldname": "custom_fleet_col_break",
			"fieldtype": "Column Break",
			"insert_after": "custom_expense_type",
		},
		{
			"fieldname": "custom_transport_type",
			"label": "Transport Type",
			"fieldtype": "Select",
			"options": "\nCompany Vehicle\nExternal Transport",
			"insert_after": "custom_fleet_col_break",
		},
		{
			"fieldname": "custom_external_transport_vendor",
			"label": "External Transport Vendor",
			"fieldtype": "Link",
			"options": "Supplier",
			"insert_after": "custom_transport_type",
			"depends_on": "eval:doc.custom_transport_type=='External Transport'",
		},
	]

	return {
		# ------------------------------------------------------------------
		# Vehicle  (ERPNext standard – Setup module).  Already has:
		# license_plate, make, model, last_odometer, chassis_no, vehicle_value,
		# employee, insurance_company, policy_no, start_date, end_date,
		# fuel_type, uom, color, wheels, doors, carbon_check_date.
		# ------------------------------------------------------------------
		"Vehicle": [
			{
				"fieldname": "custom_fleet_section",
				"label": "Fleet Details",
				"fieldtype": "Section Break",
				"insert_after": "model",
			},
			{
				"fieldname": "custom_company",
				"label": "Company",
				"fieldtype": "Link",
				"options": "Company",
				"reqd": 1,
				"default": ":Company",
				"insert_after": "custom_fleet_section",
			},
			{
				"fieldname": "custom_vehicle_type",
				"label": "Vehicle Type",
				"fieldtype": "Select",
				"options": "\nBulk Cement Tanker\nFlatbed Trailer\nTipper\nTrailer Head\nPickup\nForklift\nOther\nشاحنات\nسيارة\nسيدان\nبيك اب غمارة",
				"allow_in_quick_entry": 1,
				"insert_after": "custom_company",
			},
			{
				"fieldname": "custom_capacity",
				"label": "Capacity",
				"fieldtype": "Float",
				"in_list_view": 1,
				"insert_after": "custom_vehicle_type",
			},
			{
				"fieldname": "custom_capacity_uom",
				"label": "Capacity UOM",
				"fieldtype": "Link",
				"options": "UOM",
				"insert_after": "custom_capacity",
			},
			{
				"fieldname": "custom_committed_qty",
				"label": "Committed Qty",
				"fieldtype": "Float",
				"read_only": 1,
				"no_copy": 1,
				"insert_after": "custom_capacity_uom",
				"description": "On submitted trips that are Scheduled, Loading or In Transit.",
			},
			{
				"fieldname": "custom_on_truck_qty",
				"label": "On Truck Qty",
				"fieldtype": "Float",
				"read_only": 1,
				"no_copy": 1,
				"in_list_view": 1,
				"in_standard_filter": 1,
				"insert_after": "custom_committed_qty",
				"description": "Physical stock in the vehicle warehouse right now. Updated on every stock movement.",
			},
			{
				"fieldname": "custom_available_qty",
				"label": "Available Qty",
				"fieldtype": "Float",
				"read_only": 1,
				"no_copy": 1,
				"in_list_view": 0,
				"insert_after": "custom_on_truck_qty",
				"description": "Capacity less the larger of Committed Qty and On Truck Qty. Recounted, never incremented.",
			},
			{
				"fieldname": "custom_fleet_col_break",
				"fieldtype": "Column Break",
				"insert_after": "custom_available_qty",
			},
			{
				"fieldname": "custom_status",
				"label": "Status",
				"fieldtype": "Select",
				"options": VEHICLE_STATUS,
				"default": "Available",
				"in_list_view": 1,
				"in_standard_filter": 1,
				"insert_after": "custom_fleet_col_break",
			},
			{
				"fieldname": "custom_assigned_driver",
				"label": "Assigned Driver",
				"fieldtype": "Link",
				"options": "Driver",
				"insert_after": "custom_status",
			},
			{
				"fieldname": "custom_registration_expiry",
				"label": "Registration Expiry",
				"fieldtype": "Date",
				"insert_after": "custom_assigned_driver",
			},
			{
				"fieldname": "custom_accounting_section",
				"label": "Accounting & Stock",
				"fieldtype": "Section Break",
				"insert_after": "custom_registration_expiry",
			},
			{
				"fieldname": "custom_cost_center",
				"label": "Cost Center",
				"fieldtype": "Link",
				"options": "Cost Center",
				"read_only": 1,
				"description": "Auto-created as CC-{license plate}. All trip and periodic costs post here.",
				"insert_after": "custom_accounting_section",
			},
			{
				"fieldname": "custom_vehicle_warehouse",
				"label": "Vehicle Warehouse",
				"fieldtype": "Link",
				"options": "Warehouse",
				"read_only": 1,
				"description": "Stock loaded on the truck but not yet delivered sits here.",
				"insert_after": "custom_cost_center",
			},
			{
				"fieldname": "custom_acct_col_break",
				"fieldtype": "Column Break",
				"insert_after": "custom_vehicle_warehouse",
			},
			{
				"fieldname": "custom_asset",
				"label": "Linked Asset",
				"fieldtype": "Link",
				"options": "Asset",
				"description": "Depreciation is handled entirely by the standard Asset module.",
				"insert_after": "custom_acct_col_break",
			},
			# Created with the truck, named after the plate. An Asset cannot be
			# raised without a fixed-asset Item, so this removes that step.
			{
				"fieldname": "custom_asset_item",
				"label": "Asset Item",
				"fieldtype": "Link",
				"options": "Item",
				"read_only": 1,
				"description": "Fixed-asset Item for this vehicle, used when raising the Asset.",
				"insert_after": "custom_asset",
			},
		],
		# ------------------------------------------------------------------
		# Driver (ERPNext standard). Already carries licence no / expiry /
		# categories / employee link — no need to duplicate onto Employee.
		# ------------------------------------------------------------------
		"Driver": [
			{
				"fieldname": "custom_assigned_vehicle",
				"label": "Assigned Vehicle",
				"fieldtype": "Link",
				"options": "Vehicle",
				"insert_after": "employee",
			},
			{
				"fieldname": "custom_sync_payroll_cost_center",
				"label": "Post Salary to Vehicle Cost Center",
				"fieldtype": "Check",
				"default": "1",
				"insert_after": "custom_assigned_vehicle",
				"description": "Rewrites the driver's active Salary Structure Assignment payroll cost centers to the assigned vehicle.",
			},
		],
		# ------------------------------------------------------------------
		# Vehicle Log (HRMS standard, submittable). Extended into a full
		# maintenance log instead of building a parallel doctype.
		# ------------------------------------------------------------------
		"Vehicle Log": [
			{
				"fieldname": "custom_log_type",
				"label": "Log Type",
				"fieldtype": "Select",
				"options": "Refuelling\nPreventive Maintenance\nBreakdown Repair\nScheduled Service\nTyre Replacement\nOther",
				"default": "Refuelling",
				"in_list_view": 1,
				"in_standard_filter": 1,
				"insert_after": "employee",
			},
			{
				"fieldname": "custom_maintenance_section",
				"label": "Maintenance",
				"fieldtype": "Section Break",
				"insert_after": "service_detail",
				"depends_on": "eval:doc.custom_log_type && doc.custom_log_type!='Refuelling'",
			},
			{
				"fieldname": "custom_workshop",
				"label": "Workshop / Vendor",
				"fieldtype": "Data",
				"insert_after": "custom_maintenance_section",
			},
			{
				"fieldname": "custom_labour_cost",
				"label": "Labour Cost",
				"fieldtype": "Currency",
				"insert_after": "custom_workshop",
			},
			{
				"fieldname": "custom_stock_entry",
				"label": "Spare Parts Stock Entry",
				"fieldtype": "Link",
				"options": "Stock Entry",
				"read_only": 1,
				"insert_after": "custom_labour_cost",
			},
			{
				"fieldname": "custom_maint_col_break",
				"fieldtype": "Column Break",
				"insert_after": "custom_stock_entry",
			},
			{
				"fieldname": "custom_total_cost",
				"label": "Total Cost",
				"fieldtype": "Currency",
				"read_only": 1,
				"insert_after": "custom_maint_col_break",
			},
			{
				"fieldname": "custom_next_service_due",
				"label": "Next Service Due",
				"fieldtype": "Date",
				"insert_after": "custom_total_cost",
			},
			{
				"fieldname": "custom_next_service_odometer",
				"label": "Next Service Odometer",
				"fieldtype": "Int",
				"insert_after": "custom_next_service_due",
			},
			{
				"fieldname": "custom_cost_center",
				"label": "Cost Center",
				"fieldtype": "Link",
				"options": "Cost Center",
				"read_only": 1,
				"fetch_from": "license_plate.custom_cost_center",
				"insert_after": "custom_next_service_odometer",
			},
		],
		# ------------------------------------------------------------------
		# Supplier (ERPNext standard). One warehouse per supplier — the yard
		# at their plant a truck collects from on a direct-supply trip. Feeds
		# Delivery Trip.custom_supplier_warehouse below via fetch_from, so
		# picking the Supplier fills it in instead of asking twice.
		# ------------------------------------------------------------------
		"Supplier": [
			{
				"fieldname": "custom_default_warehouse",
				"label": "Supplier Warehouse",
				"fieldtype": "Link",
				"options": "Warehouse",
				"description": "Yard at this supplier's plant a truck collects from on a direct-supply trip.",
				"insert_after": "supplier_group",
			},
		],
		# ------------------------------------------------------------------
		# Delivery Trip (ERPNext standard, submittable) used as the Trip Sheet.
		# ------------------------------------------------------------------
		"Delivery Trip": [
			{
				"fieldname": "custom_trip_section",
				"label": "Trip Details",
				"fieldtype": "Section Break",
				"insert_after": "vehicle",
			},
			# The route in one field. Supply Source and Destination are still the
			# fields every rule reads; this drives both so a dispatcher picks the
			# journey once instead of getting the pair wrong.
			{
				"fieldname": "custom_trip_route",
				"label": "Trip Route",
				"fieldtype": "Select",
				"options": "\n".join(TRIP_ROUTES),
				"in_standard_filter": 1,
				"in_list_view": 1,
				"allow_on_submit": 1,
				"description": "Sets Supply Source and Destination together.",
				"insert_after": "custom_trip_section",
			},
			{
				"fieldname": "custom_sales_order",
				"label": "Sales Order",
				"fieldtype": "Link",
				"options": "Sales Order",
				"allow_on_submit": 1,
				"read_only": 1,
				"in_standard_filter": 1,
				"description": "Set automatically from the trip rows when they all belong to one order.",
				"insert_after": "custom_trip_route",
			},
			{
				"fieldname": "custom_delivery_location",
				"label": "Delivery Location / Site",
				"fieldtype": "Data",
				"allow_on_submit": 1,
				"in_standard_filter": 1,
				"description": "One trip serves one site. Items for another site belong on their own trip.",
				"insert_after": "custom_sales_order",
			},
			{
				"fieldname": "custom_loading_warehouse",
				"label": "Loading Warehouse",
				"fieldtype": "Link",
				"options": "Warehouse",
				"description": "Default source for every row. A row may override it.",
				"insert_after": "custom_delivery_location",
			},
			# Where the cement ends up while it is on the road. Read-only: it is
			# the truck's own warehouse, created with the Vehicle.
			{
				"fieldname": "custom_vehicle_warehouse",
				"label": "Vehicle Warehouse",
				"fieldtype": "Link",
				"options": "Warehouse",
				"read_only": 1,
				"allow_on_submit": 1,
				"fetch_from": "vehicle.custom_vehicle_warehouse",
				"description": "Stock moves here at Loading and leaves it at Delivered.",
				"insert_after": "custom_loading_warehouse",
			},
			# Legacy single-item fields. Kept (never dropped — dropping loses the
			# column) but now read-only summaries derived from the trip rows.
			{
				"fieldname": "custom_item",
				"label": "Item",
				"fieldtype": "Link",
				"options": "Item",
				"read_only": 1,
				"hidden": 1,
				"allow_on_submit": 1,
				"description": "Summary only — set when the trip carries a single item.",
				"insert_after": "custom_vehicle_warehouse",
			},
			# Hidden, not deleted: the column still feeds old reports and the
			# legacy-row migration. Dropping a Custom Field drops its column.
			{
				"fieldname": "custom_planned_qty",
				"label": "Total Planned Qty",
				"fieldtype": "Float",
				"read_only": 1,
				"hidden": 1,
				"allow_on_submit": 1,
				"insert_after": "custom_item",
			},
			{
				"fieldname": "custom_delivered_qty",
				"label": "Total Delivered Qty",
				"fieldtype": "Float",
				"read_only": 1,
				"hidden": 1,
				"allow_on_submit": 1,
				"insert_after": "custom_planned_qty",
			},
			{
				"fieldname": "custom_trip_col_break",
				"fieldtype": "Column Break",
				"insert_after": "custom_delivered_qty",
			},
			{
				"fieldname": "custom_trip_type",
				"label": "Transport Type",
				"fieldtype": "Select",
				"options": "Company Vehicle\nExternal Transport",
				"default": "Company Vehicle",
				"insert_after": "custom_trip_col_break",
			},
			{
				"fieldname": "custom_external_transporter",
				"label": "External Transporter",
				"fieldtype": "Link",
				"options": "Supplier",
				"depends_on": "eval:doc.custom_trip_type=='External Transport'",
				"insert_after": "custom_trip_type",
			},
			# Where the cement comes from. "Direct from Supplier" books a Purchase
			# Receipt straight onto the vehicle warehouse at Loading instead of a
			# Material Transfer from the yard — stock never touches Main Store.
			{
				"fieldname": "custom_supply_source",
				"label": "Supply Source",
				"fieldtype": "Select",
				"options": "Own Warehouse\nDirect from Supplier",
				"default": "Own Warehouse",
				"read_only": 1,
				"description": "Driven by Trip Route.",
				"insert_after": "custom_external_transporter",
			},
			# Where the trip ends. Customer (the normal case) or one of our own
			# warehouses (inbound from the supplier: no DN, no POD).
			{
				"fieldname": "custom_destination_type",
				"label": "Destination",
				"fieldtype": "Select",
				"options": "Customer\nOwn Warehouse\nDecide After Loading\nSupplier",
				"default": "Customer",
				"read_only": 1,
				"allow_on_submit": 1,
				"description": "Driven by Trip Route. Changed in-flight by the Destination buttons.",
				"insert_after": "custom_supply_source",
			},
			# Where this trip came from — filterable in the list view.
			{
				"fieldname": "custom_trip_source",
				"label": "Source",
				"fieldtype": "Select",
				"options": "\nSales Order\nPurchase Order\nManual",
				"read_only": 1,
				"hidden": 1,
				"no_copy": 1,
				"insert_after": "custom_destination_type",
			},
			{
				"fieldname": "custom_target_warehouse",
				"label": "Target Warehouse",
				"fieldtype": "Link",
				"options": "Warehouse",
				"allow_on_submit": 1,
				"depends_on": "eval:doc.custom_destination_type=='Own Warehouse'",
				"mandatory_depends_on": "eval:doc.custom_destination_type=='Own Warehouse'",
				"description": "Yard warehouse the cement is unloaded into at Delivered.",
				"insert_after": "custom_trip_source",
			},
			# NOTE: everything below refers to a field defined ABOVE it. Frappe's
			# create_custom_fields() walks this list in order and aborts the whole
			# run on the first field it cannot place — which leaves the pending
			# ALTER TABLE unrun and the columns missing. Keep the chain in order.
			{
				"fieldname": "custom_supplier_warehouse",
				"label": "Supplier Warehouse",
				"fieldtype": "Link",
				"options": "Warehouse",
				"depends_on": "eval:doc.custom_supply_source=='Direct from Supplier'",
				"description": "Yard at the supplier the truck collects from. Filled in from the Supplier — override here if this trip collects somewhere else.",
				"fetch_from": "custom_supplier.custom_default_warehouse",
				"insert_after": "custom_target_warehouse",
			},
			{
				"fieldname": "custom_customer_warehouse",
				"label": "Customer Warehouse",
				"fieldtype": "Link",
				"options": "Warehouse",
				"depends_on": "eval:doc.custom_destination_type=='Customer'",
				"description": "Site warehouse the cement is delivered into, when the customer has one.",
				"insert_after": "custom_supplier_warehouse",
			},
			{
				"fieldname": "custom_supplier",
				"label": "Supplier",
				"fieldtype": "Link",
				"options": "Supplier",
				"depends_on": "eval:doc.custom_supply_source=='Direct from Supplier'",
				"mandatory_depends_on": "eval:doc.custom_supply_source=='Direct from Supplier'",
				"insert_after": "custom_customer_warehouse",
			},
			{
				"fieldname": "custom_purchase_order",
				"label": "Purchase Order",
				"fieldtype": "Link",
				"options": "Purchase Order",
				"allow_on_submit": 1,
				"in_standard_filter": 1,
				"depends_on": "eval:doc.custom_supply_source=='Direct from Supplier' || doc.custom_purchase_order",
				"description": "Supplier order this trip collects against. Must be submitted before the trip can be loaded.",
				"insert_after": "custom_supplier",
			},
			{
				"fieldname": "custom_purchase_receipt",
				"label": "Purchase Receipt",
				"fieldtype": "Link",
				"options": "Purchase Receipt",
				"read_only": 1,
				"allow_on_submit": 1,
				"no_copy": 1,
				"depends_on": "custom_purchase_receipt",
				"insert_after": "custom_purchase_order",
			},
			{
				"fieldname": "custom_follow_on_trip",
				"label": "Follow-on Trip",
				"fieldtype": "Link",
				"options": "Delivery Trip",
				"read_only": 1,
				"allow_on_submit": 1,
				"no_copy": 1,
				"description": "Pickup trips only: the second, delivery-leg trip created off this one once it reached \"Trip Reached and Loaded\". Set once, by create_trip_after_pickup — stops a second one being raised for the same truck's load by mistake.",
				"insert_after": "custom_purchase_receipt",
			},
			# Actual clock times, stamped by the status buttons and correctable
			# afterwards. `departure_time` stays the PLANNED time; these two are
			# what really happened, which is what the list view and the trip
			# reports need.
			{
				"fieldname": "custom_trip_start",
				"label": "Trip Start",
				"fieldtype": "Datetime",
				"allow_on_submit": 1,
				"in_standard_filter": 1,
				"description": "Stamped when the trip is marked Loading. Editable.",
				"insert_after": "custom_purchase_receipt",
			},
			{
				"fieldname": "custom_trip_end",
				"label": "Trip End",
				"fieldtype": "Datetime",
				"allow_on_submit": 1,
				"description": "Stamped when the trip is marked Delivered. Editable.",
				"insert_after": "custom_trip_start",
			},
			{
				"fieldname": "custom_trip_duration_hours",
				"label": "Trip Duration (Hours)",
				"fieldtype": "Float",
				"precision": "2",
				"read_only": 1,
				"allow_on_submit": 1,
				"insert_after": "custom_trip_end",
			},
			{
				"fieldname": "custom_starting_odometer",
				"label": "Starting Odometer",
				"fieldtype": "Int",
				"insert_after": "custom_trip_duration_hours",
			},
			{
				"fieldname": "custom_ending_odometer",
				"label": "Ending Odometer",
				"fieldtype": "Int",
				"allow_on_submit": 1,
				"insert_after": "custom_starting_odometer",
			},
			{
				"fieldname": "custom_transportation_cost",
				"label": "Transportation Charge",
				"fieldtype": "Currency",
				"allow_on_submit": 1,
				"insert_after": "custom_ending_odometer",
				"description": "Billable freight for this trip. Posts to Transportation Revenue against the vehicle cost center.",
			},
			{
				"fieldname": "custom_transportation_item",
				"label": "Transportation Charge Item",
				"fieldtype": "Link",
				"options": "Item",
				"allow_on_submit": 1,
				"insert_after": "custom_transportation_cost",
				"description": "Overrides the default in Thameen Fleet Settings. Leave blank to use the default.",
			},
			{
				"fieldname": "custom_cost_center",
				"label": "Cost Center",
				"fieldtype": "Link",
				"options": "Cost Center",
				"read_only": 1,
				"fetch_from": "vehicle.custom_cost_center",
				"insert_after": "custom_transportation_item",
			},
			{
				"fieldname": "custom_items_section",
				"label": "Trip Items",
				"fieldtype": "Section Break",
				"insert_after": "custom_cost_center",
			},
			{
				"fieldname": "custom_trip_items",
				"label": "Trip Items",
				"fieldtype": "Table",
				"options": "Delivery Trip Item",
				# Editable after submit so the driver's actual delivered qty can be
				# recorded. Row add/remove and re-planning are blocked in
				# ThameenDeliveryTrip.before_update_after_submit.
				"allow_on_submit": 1,
				"insert_after": "custom_items_section",
			},
			{
				"fieldname": "custom_pod_section",
				"label": "Proof of Delivery",
				"fieldtype": "Section Break",
				"insert_after": "delivery_stops",
			},
			{
				"fieldname": "custom_pod_documents",
				"label": "POD Documents",
				"fieldtype": "Table",
				"options": "Trip POD Document",
				"allow_on_submit": 1,
				"insert_after": "custom_pod_section",
			},
			{
				"fieldname": "custom_pod_received",
				"label": "POD Complete",
				"fieldtype": "Check",
				"read_only": 1,
				"allow_on_submit": 1,
				"insert_after": "custom_pod_documents",
			},
		],
		# ------------------------------------------------------------------
		"Delivery Note": [
			{
				"fieldname": "custom_delivery_trip",
				"label": "Delivery Trip",
				"fieldtype": "Link",
				"options": "Delivery Trip",
				"insert_after": "customer",
			},
			{
				"fieldname": "custom_vehicle",
				"label": "Vehicle",
				"fieldtype": "Link",
				"options": "Vehicle",
				"insert_after": "custom_delivery_trip",
			},
			{
				"fieldname": "custom_driver_link",
				"label": "Driver",
				"fieldtype": "Link",
				"options": "Driver",
				"insert_after": "custom_vehicle",
			},
			{
				"fieldname": "custom_transportation_amount",
				"label": "Transportation Amount",
				"fieldtype": "Currency",
				"insert_after": "custom_driver_link",
				"description": "This note's share of the trip freight, apportioned by delivered value.",
			},
			{
				"fieldname": "custom_transportation_item",
				"label": "Transportation Charge Item",
				"fieldtype": "Link",
				"options": "Item",
				"read_only": 1,
				"insert_after": "custom_transportation_amount",
			},
		],
		"Sales Order": [
			{
				"fieldname": "custom_customer_requirement",
				"label": "Customer Requirement",
				"fieldtype": "Link",
				"options": "Customer Requirement",
				"read_only": 1,
				"insert_after": "customer_name",
			},
			{
				"fieldname": "custom_delivery_location",
				"label": "Delivery Location / Site",
				"fieldtype": "Data",
				"description": "Default site for the order. Rows may point at a different site.",
				"insert_after": "custom_customer_requirement",
			},
		],
		"Sales Order Item": [
			{
				"fieldname": "custom_delivery_location",
				"label": "Delivery Location / Site",
				"fieldtype": "Data",
				"in_list_view": 1,
				"columns": 2,
				"description": "Trips are planned one per location. Blank falls back to the order's location.",
				"insert_after": "warehouse",
			},
		],
		"Sales Invoice": [
			{
				"fieldname": "custom_billing_section",
				"label": "Consolidated Billing",
				"fieldtype": "Section Break",
				"insert_after": "due_date",
				"collapsible": 1,
			},
			{
				"fieldname": "custom_is_consolidated_run",
				"label": "Consolidated Monthly Invoice",
				"fieldtype": "Check",
				"insert_after": "custom_billing_section",
			},
			{
				"fieldname": "custom_billing_from_date",
				"label": "Billing Period From",
				"fieldtype": "Date",
				"insert_after": "custom_is_consolidated_run",
			},
			{
				"fieldname": "custom_billing_col_break",
				"fieldtype": "Column Break",
				"insert_after": "custom_billing_from_date",
			},
			{
				"fieldname": "custom_billing_to_date",
				"label": "Billing Period To",
				"fieldtype": "Date",
				"insert_after": "custom_billing_col_break",
			},
		],
		"Sales Invoice Item": [
			{
				"fieldname": "custom_delivery_trip",
				"label": "Delivery Trip",
				"fieldtype": "Link",
				"options": "Delivery Trip",
				"insert_after": "delivery_note",
			},
			{
				"fieldname": "custom_vehicle",
				"label": "Vehicle",
				"fieldtype": "Link",
				"options": "Vehicle",
				"insert_after": "custom_delivery_trip",
			},
			{
				"fieldname": "custom_is_transportation_row",
				"label": "Transportation Revenue Row",
				"fieldtype": "Check",
				"insert_after": "custom_vehicle",
			},
		],
		# ------------------------------------------------------------------
		# Purchase side – expected discount / credit note reconciliation
		# ------------------------------------------------------------------
		"Purchase Order Item": [
			{
				# The price per unit agreed with the supplier, rebate included
				# — entered by hand when the rebate is agreed. Expected Rebate
				# below is computed from this, not the other way round.
				"fieldname": "custom_agreed_net_price",
				"label": "Expected Net Price",
				"fieldtype": "Currency",
				"read_only": 0,
				"insert_after": "rate",
			},
			{
				# Computed: (this line's own rate - Expected Net Price) x
				# ordered qty — the rebate expected on this PO, fixed to the
				# PO's own rate even if the real invoice later bills
				# differently (thameen_erp.overrides.purchase.
				# _compute_rebate_from_agreed_price).
				"fieldname": "custom_expected_discount_amount",
				"label": "Expected Rebate",
				"fieldtype": "Currency",
				"read_only": 1,
				"insert_after": "custom_agreed_net_price",
			},
			{
				# Written back from the real Purchase Invoice once one is
				# submitted against this line (see
				# thameen_erp.overrides.purchase.write_back_actual_purchase_price)
				# — Expected Net Price and this sit side by side for comparison.
				"fieldname": "custom_actual_purchase_price",
				"label": "Actual Purchase Price",
				"fieldtype": "Currency",
				"read_only": 1,
				"insert_after": "custom_expected_discount_amount",
			},
			{
				# Mirrored from the Purchase Invoice line's own tracking
				# (thameen_erp.overrides.purchase._sync_po_rebate_from_pi_row)
				# — the rebate's status is visible from the PO itself, not
				# only from the invoice it actually lives on.
				"fieldname": "custom_credit_note_status",
				"label": "Credit Note Status",
				"fieldtype": "Select",
				"options": CREDIT_NOTE_STATUS,
				"default": "Not Applicable",
				"read_only": 1,
				"insert_after": "custom_actual_purchase_price",
			},
			{
				"fieldname": "custom_credit_note_received",
				"label": "Credit Note Received",
				"fieldtype": "Currency",
				"read_only": 1,
				"insert_after": "custom_credit_note_status",
			},
			{
				"fieldname": "custom_credit_note_outstanding",
				"label": "Credit Note Outstanding",
				"fieldtype": "Currency",
				"read_only": 1,
				"insert_after": "custom_credit_note_received",
			},
			# Supplier rebate — percentage comes from the Item master, the
			# amount is derived in thameen_erp.overrides.purchase_invoice.
			# A Purchase Order line is always the top of its own chain, so
			# this is where the rebate is actually computed; a Receipt or
			# Invoice line raised off it just inherits the already-rebated
			# rate (see that module's docstring).
			{
				"fieldname": "custom_rebate_percentage",
				"label": "Rebate %",
				"fieldtype": "Float",
				"fetch_from": "item_code.custom_rebate_percentage",
				"fetch_if_empty": 1,
				"in_list_view": 1,
				"columns": 1,
				"insert_after": "custom_credit_note_outstanding",
			},
			{
				"fieldname": "custom_rebate_amount",
				"label": "Rebate Amount",
				"fieldtype": "Currency",
				"read_only": 1,
				"in_list_view": 1,
				"columns": 1,
				"insert_after": "custom_rebate_percentage",
			},
		],
		"Purchase Receipt Item": [
			{
				# Carried across automatically from the Purchase Order line
				# when a receipt is made off it (get_mapped_doc's own
				# same-fieldname copy) — editable here too, for a receipt
				# raised some other way.
				"fieldname": "custom_agreed_net_price",
				"label": "Expected Net Price",
				"fieldtype": "Currency",
				"read_only": 0,
				"insert_after": "rate",
			},
			{
				# Computed from Expected Net Price against this receipt's own
				# rate, same formula as the Purchase Order
				# (thameen_erp.overrides.purchase._compute_rebate_from_agreed_price).
				"fieldname": "custom_expected_discount_amount",
				"label": "Expected Rebate",
				"fieldtype": "Currency",
				"read_only": 1,
				"insert_after": "custom_agreed_net_price",
			},
			{
				# This receipt's own rate, mirrored under the same label the
				# Purchase Order and Purchase Invoice both use — kept in sync
				# in thameen_erp.overrides.purchase.validate_purchase_receipt.
				"fieldname": "custom_actual_purchase_price",
				"label": "Actual Purchase Price",
				"fieldtype": "Currency",
				"read_only": 1,
				"insert_after": "custom_expected_discount_amount",
			},
			{
				# Mirrored from the Purchase Invoice line's own tracking,
				# same as the Purchase Order's own copy of these three
				# (thameen_erp.overrides.purchase._sync_po_rebate_from_pi_row)
				# — matched by `purchase_order_item`, not `po_detail`: that
				# is this doctype's own name for the same PO line link.
				"fieldname": "custom_credit_note_status",
				"label": "Credit Note Status",
				"fieldtype": "Select",
				"options": CREDIT_NOTE_STATUS,
				"default": "Not Applicable",
				"read_only": 1,
				"insert_after": "custom_actual_purchase_price",
			},
			{
				"fieldname": "custom_credit_note_received",
				"label": "Credit Note Received",
				"fieldtype": "Currency",
				"read_only": 1,
				"insert_after": "custom_credit_note_status",
			},
			{
				"fieldname": "custom_credit_note_outstanding",
				"label": "Credit Note Outstanding",
				"fieldtype": "Currency",
				"read_only": 1,
				"insert_after": "custom_credit_note_received",
			},
			# Supplier rebate — only actually applied to a line with no
			# Purchase Order behind it (thameen_erp.overrides.
			# purchase_invoice._raised_from_purchase_order); a line raised
			# off a PO already carries that PO's own rate.
			{
				"fieldname": "custom_rebate_percentage",
				"label": "Rebate %",
				"fieldtype": "Float",
				"fetch_from": "item_code.custom_rebate_percentage",
				"fetch_if_empty": 1,
				"in_list_view": 1,
				"columns": 1,
				"insert_after": "custom_credit_note_outstanding",
			},
			{
				"fieldname": "custom_rebate_amount",
				"label": "Rebate Amount",
				"fieldtype": "Currency",
				"read_only": 1,
				"in_list_view": 1,
				"columns": 1,
				"insert_after": "custom_rebate_percentage",
			},
		],
		"Purchase Invoice Item": [
			{
				# Carried across automatically from the Purchase Order line
				# (get_mapped_doc's same-fieldname copy) — editable here too,
				# for an invoice with no Purchase Order behind it.
				"fieldname": "custom_agreed_net_price",
				"label": "Expected Net Price",
				"fieldtype": "Currency",
				"read_only": 0,
				"insert_after": "rate",
			},
			{
				# Computed: (this invoice's own rate - Expected Net Price) x
				# qty — the REAL rebate due, using the price actually billed
				# rather than the Purchase Order's own rate (which may
				# differ — see the Supplier Credit Note Variance report's
				# own price-flag column). This is the figure Supplier Credit
				# Note fetches as the amount to request back.
				"fieldname": "custom_expected_discount_amount",
				"label": "Rebate Due",
				"fieldtype": "Currency",
				"read_only": 1,
				"insert_after": "custom_agreed_net_price",
			},
			{
				# On the invoice itself this is just its own `rate`, mirrored
				# under the same label the Purchase Order shows (there it is
				# pulled in from elsewhere — see
				# thameen_erp.overrides.purchase.write_back_actual_purchase_price)
				# — kept in sync in validate_purchase_invoice.
				"fieldname": "custom_actual_purchase_price",
				"label": "Actual Purchase Price",
				"fieldtype": "Currency",
				"read_only": 1,
				"insert_after": "custom_expected_discount_amount",
			},
			{
				"fieldname": "custom_credit_note_status",
				"label": "Credit Note Status",
				"fieldtype": "Select",
				"options": CREDIT_NOTE_STATUS,
				"default": "Not Applicable",
				"read_only": 1,
				"insert_after": "custom_actual_purchase_price",
			},
			{
				"fieldname": "custom_credit_note_received",
				"label": "Credit Note Received",
				"fieldtype": "Currency",
				"read_only": 1,
				"insert_after": "custom_credit_note_status",
			},
			{
				# Expected Discount minus Credit Note Received, floored at 0 —
				# kept in sync on every save (thameen_erp.overrides.purchase.
				# _sync_credit_note_outstanding) and whenever a Credit Note
				# applies against this line (write_back_actual_purchase_price's
				# sibling, apply_credit_note_to_rebate).
				"fieldname": "custom_credit_note_outstanding",
				"label": "Credit Note Outstanding",
				"fieldtype": "Currency",
				"read_only": 1,
				"insert_after": "custom_credit_note_received",
			},
			{
				"fieldname": "custom_vehicle",
				"label": "Vehicle",
				"fieldtype": "Link",
				"options": "Vehicle",
				"insert_after": "cost_center",
			},
			# Supplier rebate — percentage comes from the Item master, the
			# amount is derived in thameen_erp.overrides.purchase_invoice.
			# in_list_view so both are visible in the Items grid without
			# expanding the row.
			{
				"fieldname": "custom_rebate_percentage",
				"label": "Rebate %",
				"fieldtype": "Float",
				"fetch_from": "item_code.custom_rebate_percentage",
				"fetch_if_empty": 1,
				"in_list_view": 1,
				"columns": 1,
				"insert_after": "custom_credit_note_received",
			},
			{
				"fieldname": "custom_rebate_amount",
				"label": "Rebate Amount",
				"fieldtype": "Currency",
				"read_only": 1,
				"in_list_view": 1,
				"columns": 1,
				"insert_after": "custom_rebate_percentage",
			},
		],
		"Purchase Invoice": vehicle_expense_block
		+ [
			{
				"fieldname": "custom_rebate_section",
				"label": "Rebate",
				"fieldtype": "Section Break",
				"insert_after": "due_date",
			},
			{
				"fieldname": "custom_add_rebate",
				"label": "Add Rebate",
				"fieldtype": "Check",
				"description": "Reduce each item's rate by its rebate percentage.",
				"insert_after": "custom_rebate_section",
			},
		],
		"Journal Entry": vehicle_expense_block,
		"Journal Entry Account": [
			{
				"fieldname": "custom_vehicle",
				"label": "Vehicle",
				"fieldtype": "Link",
				"options": "Vehicle",
				"insert_after": "cost_center",
			},
		],
		"Expense Claim": vehicle_expense_block,
		"Expense Claim Detail": [
			{
				"fieldname": "custom_vehicle",
				"label": "Vehicle",
				"fieldtype": "Link",
				"options": "Vehicle",
				"insert_after": "cost_center",
			},
		],
		# ------------------------------------------------------------------
		"Asset": [
			{
				"fieldname": "custom_vehicle",
				"label": "Vehicle",
				"fieldtype": "Link",
				"options": "Vehicle",
				"insert_after": "asset_category",
			},
		],
		"Warehouse": [
			{
				"fieldname": "custom_is_vehicle_warehouse",
				"label": "Is Vehicle Warehouse",
				"fieldtype": "Check",
				"insert_after": "is_group",
			},
			{
				"fieldname": "custom_linked_vehicle",
				"label": "Linked Vehicle",
				"fieldtype": "Link",
				"options": "Vehicle",
				"depends_on": "custom_is_vehicle_warehouse",
				"insert_after": "custom_is_vehicle_warehouse",
			},
		],
		"Stock Entry": [
			{
				"fieldname": "custom_delivery_trip",
				"label": "Delivery Trip",
				"fieldtype": "Link",
				"options": "Delivery Trip",
				"insert_after": "purpose",
			},
			{
				"fieldname": "custom_vehicle",
				"label": "Vehicle",
				"fieldtype": "Link",
				"options": "Vehicle",
				"insert_after": "custom_delivery_trip",
			},
			{
				"fieldname": "custom_vehicle_load_type",
				"label": "Vehicle Load Type",
				"fieldtype": "Select",
				"options": "\nTrip Loading\nManual Load\nManual Unload\nInbound Unload\nRemainder Unload",
				"read_only": 1,
				"in_standard_filter": 1,
				"insert_after": "custom_vehicle",
			},
		],
		"Delivery Trip Item": [
			{
				# What happens to the gap between Planned Qty and Delivered Qty
				# once a customer trip is marked Delivered — "Keep in Vehicle"
				# (the system's own default, nothing moves) matches what already
				# happened silently before this field existed: an undelivered
				# remainder just stayed in the vehicle warehouse. "Unload to
				# Main Warehouse" instead raises a Material Transfer back to the
				# trip's own loading warehouse
				# (thameen_erp.overrides.delivery_trip.DeliveryTrip.
				# unload_remainder_to_warehouse). Typically bagged cement goes
				# back to the warehouse while bulk cement stays loaded for the
				# next job, but this is the dispatcher's own call per item, not
				# something the system decides from the item itself.
				"fieldname": "custom_remainder_action",
				"label": "Remainder",
				"fieldtype": "Select",
				"options": "Keep in Vehicle\nUnload to Main Warehouse",
				"default": "Keep in Vehicle",
				"insert_after": "delivered_qty",
			},
		],
		"Purchase Order": [
			{
				"fieldname": "custom_delivery_trip",
				"label": "Delivery Trip",
				"fieldtype": "Link",
				"options": "Delivery Trip",
				"read_only": 1,
				"insert_after": "supplier_name",
				"description": "Raised from a Delivery Trip — either to cover a stock shortfall or for a direct-from-supplier delivery.",
			},
			{
				"fieldname": "custom_rebate_section",
				"label": "Rebate",
				"fieldtype": "Section Break",
				"insert_after": "schedule_date",
			},
			{
				"fieldname": "custom_add_rebate",
				"label": "Add Rebate",
				"fieldtype": "Check",
				"default": "1",
				"description": "Reduce each item's rate by its rebate percentage.",
				"insert_after": "custom_rebate_section",
			},
		],
		"Purchase Receipt": [
			{
				"fieldname": "custom_delivery_trip",
				"label": "Delivery Trip",
				"fieldtype": "Link",
				"options": "Delivery Trip",
				"read_only": 1,
				"insert_after": "supplier_name",
			},
			{
				"fieldname": "custom_vehicle",
				"label": "Vehicle",
				"fieldtype": "Link",
				"options": "Vehicle",
				"read_only": 1,
				"insert_after": "custom_delivery_trip",
			},
			{
				"fieldname": "custom_pickup_vehicles_section",
				"label": "Pickup Vehicles",
				"fieldtype": "Section Break",
				"insert_after": "custom_vehicle",
				"collapsible": 1,
			},
			{
				"fieldname": "custom_pickup_vehicles",
				"label": "Pickup Vehicles",
				"fieldtype": "Table",
				"options": "Purchase Receipt Pickup Vehicle",
				"insert_after": "custom_pickup_vehicles_section",
			},
			{
				"fieldname": "custom_rebate_section",
				"label": "Rebate",
				"fieldtype": "Section Break",
				"insert_after": "custom_pickup_vehicles",
			},
			{
				# Only acts on a line with no Purchase Order behind it -- one
				# raised off a PO already carries that PO's own (possibly
				# already rebated) rate untouched. See thameen_erp.overrides.
				# purchase_invoice's module docstring.
				"fieldname": "custom_add_rebate",
				"label": "Add Rebate",
				"fieldtype": "Check",
				"default": "1",
				"description": "Reduce each item's rate by its rebate percentage. Only applies to lines with no Purchase Order behind them.",
				"insert_after": "custom_rebate_section",
			},
		],
		"Material Request": [
			{
				"fieldname": "custom_delivery_trip",
				"label": "Delivery Trip",
				"fieldtype": "Link",
				"options": "Delivery Trip",
				"read_only": 1,
				"insert_after": "material_request_type",
			},
			{
				"fieldname": "custom_vehicle",
				"label": "Vehicle",
				"fieldtype": "Link",
				"options": "Vehicle",
				"read_only": 1,
				"insert_after": "custom_delivery_trip",
			},
		],
	}


def install_customisations():
	fields = get_custom_fields()

	# Only install for doctypes that actually exist on this site, so a site
	# without hrms installed does not blow up the whole migrate.
	installed = {}
	for doctype, defs in fields.items():
		if not defs:
			continue
		if not frappe.db.exists("DocType", doctype):
			frappe.log_error(
				f"Thameen ERP: skipping custom fields for missing DocType {doctype}",
				"Thameen ERP Install",
			)
			continue
		installed[doctype] = defs

	_create_custom_fields_safely(installed)
	_sync_missing_columns(installed)

	_apply_property_setters()
	_apply_item_grid_columns()
	_unrequire_stray_custom_fields()
	_clear_stray_custom_field_descriptions()
	frappe.clear_cache()


# Fieldtypes that live only in the form layout — they never get a DB column,
# so they must be excluded from the column reconciliation below.
LAYOUT_ONLY_FIELDTYPES = {
	"Section Break",
	"Column Break",
	"Tab Break",
	"Table",
	"Table MultiSelect",
	"HTML",
	"Button",
	"Heading",
	"Fold",
}


def _create_custom_fields_safely(fields_by_doctype: dict):
	"""Install the custom fields without letting one bad definition sink the rest.

	`create_custom_fields` walks every doctype and every field in a single
	loop, and it only swallows DuplicateEntryError. Any other failure escapes
	and aborts the whole run — so every field after the failing one is never
	created, and, worse, the batched `frappe.db.updatedb()` at the end of that
	function never executes. The result is a site whose Custom Field rows and
	form layout look right while the underlying table has no columns, which
	surfaces much later as `Unknown column 'custom_trip_start' in 'SET'`.

	So: try each doctype as its own batch (fast path), and if that batch
	fails, retry that doctype field by field so only the genuinely broken
	definition is lost.
	"""
	for doctype, defs in fields_by_doctype.items():
		try:
			create_custom_fields({doctype: defs}, update=True)
			continue
		except Exception:
			frappe.log_error(
				frappe.get_traceback(),
				f"Thameen ERP: custom field batch failed for {doctype}",
			)

		for df in defs:
			try:
				create_custom_fields({doctype: [df]}, update=True)
			except Exception:
				frappe.log_error(
					frappe.get_traceback(),
					f"Thameen ERP: custom field {doctype}.{df.get('fieldname')}",
				)


def _sync_missing_columns(fields_by_doctype: dict):
	"""Make sure every field we just defined actually has a column behind it.

	This is the safety net for the failure described above, and for sites where
	a previous version of this app aborted mid-install. `updatedb` is
	idempotent, so it costs nothing on a healthy site.
	"""
	for doctype, defs in fields_by_doctype.items():
		wanted = [
			df["fieldname"]
			for df in defs
			if df.get("fieldtype") not in LAYOUT_ONLY_FIELDTYPES and df.get("fieldname")
		]
		if not wanted:
			continue

		try:
			missing = [f for f in wanted if not frappe.db.has_column(doctype, f)]
		except Exception:
			continue

		if not missing:
			continue

		frappe.clear_cache(doctype=doctype)
		try:
			frappe.db.updatedb(doctype)
		except Exception:
			frappe.log_error(
				frappe.get_traceback(),
				f"Thameen ERP: could not add columns {missing} to {doctype}",
			)


def _unrequire_stray_custom_fields():
	"""Sites customised by hand sometimes carry a Custom Field like
	`sales_order` on Delivery Trip marked mandatory. Inbound trips (Supplier →
	My Warehouse) have no Sales Order by design, so any such flag breaks them
	with a MandatoryError. Clear it wherever it is found — the real rule
	(customer trips need an SO per row at submit) lives in
	ThameenDeliveryTrip, not in field flags."""
	stray = frappe.get_all(
		"Custom Field",
		filters={
			"dt": ("in", ["Delivery Trip", "Delivery Trip Item"]),
			"fieldname": ("in", ["sales_order", "so_detail", "customer", "custom_sales_order"]),
			"reqd": 1,
		},
		pluck="name",
	)
	for name in stray:
		frappe.db.set_value("Custom Field", name, "reqd", 0, update_modified=False)
	if stray:
		frappe.clear_cache(doctype="Delivery Trip")


def _clear_stray_custom_field_descriptions():
	"""`create_custom_fields(update=True)` only ever sets properties present
	in the dict it is given — dropping "description" from a field's
	definition here does not clear an already-installed one, it just stops
	writing it again. Blank it by hand, once, for whichever fields this app
	no longer wants a description on."""
	for name in ("Purchase Receipt-custom_pickup_vehicles_section",):
		if frappe.db.exists("Custom Field", name):
			frappe.db.set_value("Custom Field", name, "description", "", update_modified=False)


def _apply_property_setters():
	"""Small UX tweaks on standard doctypes."""
	setters = [
		# Delivery Trip status gains the states the cement flow needs, plus
		# the pickup leg's own three (see PICKUP_LIFECYCLE in
		# overrides.delivery_trip) — grouped right after Draft since a
		# pickup trip never passes through any of Scheduled..Completed.
		(
			"Delivery Trip",
			"status",
			"options",
			"Draft\nTrip Started\nTrip Reached and Loaded\nTrip Reached\n"
			"Scheduled\nLoading\nIn Transit\nDelivered\nPOD Pending\nCompleted\nCancelled",
			"Text",
		),
		# `total_distance` is recomputed from the odometer readings, which are
		# entered after the trip is submitted. Without this, validate() raises
		# UpdateAfterSubmitError on every post-submit save.
		("Delivery Trip", "total_distance", "allow_on_submit", "1", "Check"),
		# This app dispatches against Sales Order lines, not Google-Maps stops.
		# Standard ERPNext makes `delivery_stops` mandatory, which blocked every
		# trip that had no customer Address record.
		("Delivery Trip", "delivery_stops", "reqd", "0", "Check"),
		# A trip is planned before dispatch picks a truck. Submission still
		# requires a vehicle — enforced in ThameenDeliveryTrip.validate.
		("Delivery Trip", "vehicle", "reqd", "0", "Check"),
		# A trip row only has a Sales Order when the trip goes to a customer.
		# Inbound trips (Supplier -> My Warehouse) have none, and some sites
		# had these marked mandatory via Customize Form or an old doctype
		# version, which broke every inbound trip with a MandatoryError.
		# The real rule (customer trips need an SO per row at submit) is
		# enforced in ThameenDeliveryTrip._validate_trip_items instead.
		("Delivery Trip Item", "sales_order", "reqd", "0", "Check"),
		("Delivery Trip Item", "so_detail", "reqd", "0", "Check"),
		("Delivery Trip", "custom_sales_order", "reqd", "0", "Check"),
		("Delivery Trip", "sales_order", "reqd", "0", "Check"),
		("Delivery Trip", "customer", "reqd", "0", "Check"),
		("Vehicle", "license_plate", "label", "Vehicle Number", "Data"),
		# The list used to show the driver's name as the row title. Dispatch
		# wants the trip ID, with status / vehicle / driver as columns and
		# filters beside it.
		("Delivery Trip", None, "title_field", "", "Data"),
		("Delivery Trip", None, "show_title_field_in_link", "0", "Check"),
		("Delivery Trip", "vehicle", "in_list_view", "1", "Check"),
		("Delivery Trip", "vehicle", "in_standard_filter", "1", "Check"),
		("Delivery Trip", "driver", "in_list_view", "1", "Check"),
		("Delivery Trip", "driver", "in_standard_filter", "1", "Check"),
		("Delivery Trip", "driver_name", "in_list_view", "0", "Check"),
		("Delivery Trip", "status", "in_standard_filter", "1", "Check"),
		# Dispatch filters the trip list by order as often as by truck.
		("Delivery Trip", "custom_sales_order", "in_standard_filter", "1", "Check"),
		# Planned Qty opens at 0, not 1. The DocType already ships default 0,
		# but a site that touched this field through Customize Form carries a
		# Property Setter that wins over it — so it is reasserted here on every
		# migrate rather than left to whatever the site last saved.
		("Delivery Trip Item", "qty", "default", "0", "Data"),
		("Customer Requirement Item", "qty", "default", "0", "Data"),
		# The list also carries the actual clock times, not just the planned
		# departure — dispatch asks "when did it go out and come back" as well
		# as "when was it meant to". Planned and Delivered Qty sit next to
		# them so the list answers "how much, and when" without opening the
		# trip.
		("Delivery Trip", "departure_time", "in_list_view", "1", "Check"),
		("Delivery Trip", "custom_trip_start", "in_list_view", "1", "Check"),
		("Delivery Trip", "custom_trip_end", "in_list_view", "1", "Check"),
		("Delivery Trip", "custom_planned_qty", "in_list_view", "1", "Check"),
		("Delivery Trip", "custom_delivered_qty", "in_list_view", "1", "Check"),
		(
			"Delivery Trip",
			None,
			"search_fields",
			"vehicle,driver,status,custom_sales_order,custom_purchase_order",
			"Data",
		),
		# ------------------------------------------------------------------
		# Delivery Trip form slimming. Trip Route already sets Supply Source
		# and Destination together, so the pair stays on the doctype (every
		# validation rule still reads them) but off the form — a dispatcher
		# has one thing to pick, not three. Customer Warehouse is filled
		# automatically the same way. Odometer readings and Cost Center are
		# still recorded, just not on this form. Nothing here is deleted —
		# clearing the Property Setter (or unticking Hidden in Customize
		# Form) brings any field straight back, with whatever value it
		# already holds intact.
		#
		# Transport Type used to be on this hidden list too, set to "Company
		# Vehicle" only by the code that auto-creates trips, with no way for
		# a dispatcher to ever pick "External Transport" by hand — so the
		# External Transporter field it reveals was unreachable. It is shown
		# again so a trip actually carried by a third-party carrier can be
		# marked as one.
		#
		# Calculate Estimated Arrival Times and Optimize Route are standard
		# ERPNext buttons that call the Google Maps Distance Matrix API —
		# unused here, since dispatch does not route trips by geocoded stops.
		# Total Estimated Distance is the number those same Maps calls fill
		# in — with the buttons gone, nothing on this site ever sets it.
		# ------------------------------------------------------------------
		("Delivery Trip", "custom_trip_type", "hidden", "0", "Check"),
		*[
			("Delivery Trip", fieldname, "hidden", "1", "Check")
			for fieldname in (
				"custom_follow_on_trip",
				"custom_loading_warehouse",
				"custom_supply_source",
				"custom_destination_type",
				"custom_customer_warehouse",
				"custom_starting_odometer",
				"custom_ending_odometer",
				"custom_cost_center",
				"calculate_arrival_time",
				"optimize_route",
				"total_distance",
				"custom_trip_start",
				"custom_trip_end",
				"custom_trip_duration_hours",
				"custom_transportation_cost",
				"custom_transportation_item",
				"custom_supplier_warehouse",
				# The section header itself — hiding a Section Break hides
				# everything under it up to the next one, so this takes the
				# "Delivery Stop" table with it. Dispatch here plans against
				# Sales Order lines, not geocoded map stops.
				"delivery_service_stops",
			)
		],
		# ------------------------------------------------------------------
		# Sales Order / Sales Invoice form slimming.
		#
		# Cement distribution runs in one currency off one price list, with no
		# shipping rules, no Incoterms and no barcode scanning, so these
		# sections are noise on every order. Hiding a Section Break or a Tab
		# Break hides everything inside it, which is why the sections are
		# hidden rather than each field individually.
		#
		# Nothing is deleted — clearing the Property Setter (or unticking
		# Hidden in Customize Form) brings any of them straight back.
		# ------------------------------------------------------------------
		*[
			(doctype, fieldname, "hidden", "1", "Check")
			for doctype in ("Sales Order", "Sales Invoice")
			for fieldname in (
				"accounting_dimensions_section",
				"currency_and_price_list",
				"shipping_rule",
				"incoterm",
				"named_place",
				"scan_barcode",
			)
		],
		# The "More Info" tab is a Tab Break on both, but they do not share a
		# fieldname: Sales Order calls it `more_info`, Sales Invoice
		# `more_info_tab` (where `more_info` is the Accounting Details section
		# inside that tab).
		("Sales Order", "more_info", "hidden", "1", "Check"),
		("Sales Invoice", "more_info_tab", "hidden", "1", "Check"),
		# ------------------------------------------------------------------
		# Purchase Order / Purchase Receipt / Purchase Invoice form slimming.
		#
		# Same reasoning as the sales side above: one currency, one price
		# list, no shipping rules, no Incoterms, no barcode scanning. On all
		# three purchase doctypes the "More Info" tab is called
		# `more_info_tab` (unlike Sales Order, where it is `more_info`).
		#
		# Nothing is deleted. Every one of these comes back by clearing the
		# Property Setter, or by unticking Hidden in Customize Form.
		# ------------------------------------------------------------------
		*[
			(doctype, fieldname, "hidden", "1", "Check")
			for doctype in ("Purchase Order", "Purchase Receipt", "Purchase Invoice")
			for fieldname in (
				"accounting_dimensions_section",
				"currency_and_price_list",
				"shipping_rule",
				"incoterm",
				"named_place",
				"scan_barcode",
				"more_info_tab",
			)
		],
		# Timesheet billing is a services feature — cement is sold by the
		# tonne, never by the hour. Sales Invoice is the only one of these
		# five doctypes that has a timesheet at all: the `time_sheet_list`
		# section holds the `timesheets` table, so hiding the section hides
		# the table with it. Sales Order / Purchase Order / Purchase Receipt
		# / Purchase Invoice carry no timesheet fields, hence nothing to do.
		("Sales Invoice", "time_sheet_list", "hidden", "1", "Check"),
		# Committed Qty and Available Qty are still computed and used internally
		# (capacity checks read them live, never from the cache) but reading two
		# extra numbers next to On Truck Qty on the form was just noise for
		# dispatch — On Truck Qty is the one figure that matters at a glance.
		# Nothing is deleted: both fields, and the Truck Stock dialog that still
		# shows Committed Qty, are unaffected.
		("Vehicle", "custom_committed_qty", "hidden", "1", "Check"),
		("Vehicle", "custom_available_qty", "hidden", "1", "Check"),
	]
	for doctype, fieldname, prop, value, prop_type in setters:
		try:
			make_property_setter(
				doctype, fieldname, prop, value, prop_type, for_doctype=not fieldname
			)
		except Exception:
			frappe.log_error(frappe.get_traceback(), "Thameen ERP Property Setter")

	_apply_delivery_trip_field_order()


def _apply_delivery_trip_field_order():
	"""Reorder the Delivery Trip form via the same `field_order` Property
	Setter Customize Form's own drag-and-drop reordering writes — never
	applied if the hand-written list above and the doctype's actual fields
	have drifted apart (a field added or removed since), so a stale list
	can only fail loud, never quietly drop a field off the form.
	"""
	actual = {df.fieldname for df in frappe.get_meta("Delivery Trip").fields}
	wanted = set(DELIVERY_TRIP_FIELD_ORDER)

	if actual != wanted:
		frappe.log_error(
			f"Delivery Trip field_order list is out of date — missing {wanted - actual}, "
			f"unknown {actual - wanted}. Not applied; update DELIVERY_TRIP_FIELD_ORDER in install.py.",
			"Thameen ERP Property Setter",
		)
		return

	try:
		make_property_setter(
			"Delivery Trip", None, "field_order", json.dumps(DELIVERY_TRIP_FIELD_ORDER), "Small Text",
			for_doctype=True,
		)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Thameen ERP Property Setter")


# ---------------------------------------------------------------------------
# Item table (grid) columns
# ---------------------------------------------------------------------------
# What the yard and accounts actually read off the items grid, left to right.
#
# `in_list_view` controls the GRID COLUMNS only — every field stays on the
# document and stays editable in the row's expanded form (the pencil / arrow
# on each row). Nothing here removes a field or its behaviour.
#
# The grid's left-to-right order follows the child DocType's own field order,
# not the order written below, so the date column lands where ERPNext keeps
# it (just before Qty on Sales Order / Purchase Order, after Amount on
# Purchase Receipt). Anyone who wants a different order can drag the columns
# with the grid's own settings button — that is a per-user preference and it
# wins over everything set here.
#
# Only the doctypes that HAVE a date field get one: Sales Order Item carries
# `delivery_date`, Purchase Order / Purchase Receipt Item carry
# `schedule_date` ("Required By"). Sales Invoice Item and Purchase Invoice
# Item have no delivery date field at all — an invoice bills what already
# moved — so those two simply have no date column to show.
#
# `actual_qty` is the field labelled "Qty (Warehouse)", and it is asked for on
# Sales Order only: that is where knowing the stock on hand decides whether
# the line can be promised.
ITEM_GRID_COLUMNS = {
	"Sales Order Item": [
		"item_code",
		"item_name",
		"qty",
		"uom",
		"rate",
		"delivery_date",
		"amount",
		"actual_qty",
	],
	"Sales Invoice Item": ["item_code", "item_name", "qty", "uom", "rate", "amount"],
	"Purchase Order Item": [
		"item_code",
		"item_name",
		"qty",
		"uom",
		"rate",
		"schedule_date",
		"amount",
	],
	"Purchase Receipt Item": [
		"item_code",
		"item_name",
		"qty",
		"uom",
		"rate",
		"schedule_date",
		"amount",
	],
	"Purchase Invoice Item": ["item_code", "item_name", "qty", "uom", "rate", "amount"],
}

# Column widths in grid units. Frappe v15 drops any column past a total of
# 10, so these are kept deliberately tight — eight columns at these widths
# add up to exactly 10 and all of them survive on both v15 and v16.
GRID_COLUMN_WIDTHS = {
	"item_code": 2,
	"item_name": 2,
	"qty": 1,
	"uom": 1,
	"rate": 1,
	"delivery_date": 1,
	"schedule_date": 1,
	"amount": 1,
	"actual_qty": 1,
}


def _apply_item_grid_columns():
	"""Show exactly the wanted columns in each items grid, and no others.

	Columns are turned OFF by fieldname only when the field is a standard
	ERPNext one — a custom field another app (or this one) put in the grid on
	purpose is left where it is, since it is not ours to take away.
	"""
	for doctype, wanted in ITEM_GRID_COLUMNS.items():
		if not frappe.db.exists("DocType", doctype):
			continue

		try:
			meta = frappe.get_meta(doctype)
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"Thameen ERP grid columns: {doctype}")
			continue

		wanted_set = set(wanted)
		changes = []

		for df in meta.fields:
			if df.fieldtype in LAYOUT_ONLY_FIELDTYPES:
				continue

			if df.fieldname in wanted_set:
				changes.append((df.fieldname, "in_list_view", "1", "Check"))
				changes.append(
					(
						df.fieldname,
						"columns",
						str(GRID_COLUMN_WIDTHS.get(df.fieldname, 1)),
						"Int",
					)
				)
			elif df.in_list_view and not getattr(df, "is_custom_field", False):
				# A standard column the grid shows today that is not on the
				# list — e.g. Warehouse, or Rejected Qty on Purchase Receipt.
				# It stays on the row, it just stops taking grid width.
				changes.append((df.fieldname, "in_list_view", "0", "Check"))

		for fieldname, prop, value, prop_type in changes:
			try:
				make_property_setter(doctype, fieldname, prop, value, prop_type)
			except Exception:
				frappe.log_error(
					frappe.get_traceback(),
					f"Thameen ERP grid column {doctype}.{fieldname}",
				)

		frappe.clear_cache(doctype=doctype)


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------

ROLES = [
	"Fleet Manager",
	"Operation Manager",
	"Sales Approver",
	"Finance Approver",
	"Credit Note Officer",
	"Executive Viewer",
]

# Read-only access for the Executive Dashboard and the reports it drills
# into. Executive Viewer never gets write/create/delete/submit anywhere —
# it exists to look, not to touch.
EXECUTIVE_VIEWER_READ_DOCTYPES = [
	"Sales Invoice",
	"Purchase Invoice",
	"Delivery Trip",
	"Vehicle",
	"Vehicle Document",
	"Driver",
	"Supplier Credit Note",
	"Customer Credit Note",
	"GL Entry",
]


def create_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc(
				{"doctype": "Role", "role_name": role, "desk_access": 1}
			).insert(ignore_permissions=True)


def grant_executive_viewer_permissions():
	from frappe.permissions import add_permission

	for doctype in EXECUTIVE_VIEWER_READ_DOCTYPES:
		if not frappe.db.exists(
			"Custom DocPerm", {"parent": doctype, "role": "Executive Viewer", "permlevel": 0}
		):
			add_permission(doctype, "Executive Viewer", permlevel=0, ptype="read")


# ---------------------------------------------------------------------------
# Workflow for Customer Requirement
# ---------------------------------------------------------------------------


def create_workflow():
	if not frappe.db.exists("DocType", "Customer Requirement"):
		return
	if frappe.db.exists("Workflow", "Customer Requirement Approval"):
		return

	for state, style in [
		("Draft", "Danger"),
		("Pending Sales Approval", "Warning"),
		("Pending Finance Approval", "Warning"),
		("Approved", "Success"),
		("Rejected", "Danger"),
	]:
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc(
				{"doctype": "Workflow State", "workflow_state_name": state, "style": style}
			).insert(ignore_permissions=True)

	for action in ["Submit for Approval", "Approve", "Reject", "Return to Draft"]:
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc(
				{"doctype": "Workflow Action Master", "workflow_action_name": action}
			).insert(ignore_permissions=True)

	wf = frappe.get_doc(
		{
			"doctype": "Workflow",
			"workflow_name": "Customer Requirement Approval",
			"document_type": "Customer Requirement",
			"workflow_state_field": "workflow_state",
			"is_active": 1,
			"send_email_alert": 1,
			"states": [
				{
					"state": "Draft",
					"doc_status": "0",
					"allow_edit": "Sales User",
					"update_field": "status",
					"update_value": "Draft",
				},
				{
					"state": "Pending Sales Approval",
					"doc_status": "1",
					"allow_edit": "Sales Approver",
					"update_field": "status",
					"update_value": "Pending Sales Approval",
				},
				{
					"state": "Pending Finance Approval",
					"doc_status": "1",
					"allow_edit": "Finance Approver",
					"update_field": "status",
					"update_value": "Pending Finance Approval",
				},
				{
					"state": "Approved",
					"doc_status": "1",
					"allow_edit": "Finance Approver",
					"update_field": "status",
					"update_value": "Approved",
				},
				{
					"state": "Rejected",
					"doc_status": "1",
					"allow_edit": "Sales Approver",
					"update_field": "status",
					"update_value": "Rejected",
				},
			],
			"transitions": [
				{
					"state": "Draft",
					"action": "Submit for Approval",
					"next_state": "Pending Sales Approval",
					"allowed": "Sales User",
					"allow_self_approval": 1,
				},
				{
					"state": "Pending Sales Approval",
					"action": "Approve",
					"next_state": "Pending Finance Approval",
					"allowed": "Sales Approver",
					"allow_self_approval": 0,
				},
				{
					"state": "Pending Sales Approval",
					"action": "Reject",
					"next_state": "Rejected",
					"allowed": "Sales Approver",
					"allow_self_approval": 1,
				},
				{
					"state": "Pending Finance Approval",
					"action": "Approve",
					"next_state": "Approved",
					"allowed": "Finance Approver",
					"allow_self_approval": 0,
				},
				{
					"state": "Pending Finance Approval",
					"action": "Reject",
					"next_state": "Rejected",
					"allowed": "Finance Approver",
					"allow_self_approval": 1,
				},
			],
		}
	)
	wf.insert(ignore_permissions=True)

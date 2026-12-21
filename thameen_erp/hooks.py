app_name = "thameen_erp"
app_title = "Thameen ERP"
app_publisher = "NextOraTrade"
app_description = "Cement distribution & fleet management layer on ERPNext + Frappe HR"
app_email = "dev@nextoratrade.com"
app_license = "mit"
required_apps = ["frappe/erpnext", "frappe/hrms"]

# ---------------------------------------------------------------------------
# Installation
# ---------------------------------------------------------------------------
after_install = "thameen_erp.install.after_install"
after_migrate = "thameen_erp.install.after_migrate"

# ---------------------------------------------------------------------------
# Assets
# ---------------------------------------------------------------------------
doctype_js = {
	"Purchase Order": "public/js/purchase_order.js",
	"Purchase Receipt": ["public/js/trip_planner.js", "public/js/purchase_receipt.js"],
	"Vehicle": "public/js/vehicle.js",
	"Delivery Trip": "public/js/delivery_trip.js",
	"Sales Order": ["public/js/trip_planner.js", "public/js/sales_order.js"],
	"Sales Invoice": "public/js/sales_invoice.js",
	"Purchase Invoice": "public/js/purchase_invoice.js",
	"Journal Entry": "public/js/fleet_expense.js",
	"Expense Claim": "public/js/fleet_expense.js",
	"Driver": "public/js/driver.js",
	"Customer Credit Note": "public/js/customer_credit_note.js",
}

# QR codes for the "Debit Note" (Purchase Invoice) and "Tax Credit Note"
# (Sales Invoice) print formats.
jinja = {
	"methods": [
		"thameen_erp.utils.print_qr.get_debit_note_qr",
		"thameen_erp.utils.print_qr.get_customer_credit_note_qr",
		"thameen_erp.utils.print_qr.get_credit_note_zatca_qr",
		"thameen_erp.utils.print_qr.get_customer_credit_note_print_qr",
		"thameen_erp.utils.print_tax_breakup.get_item_wise_vat_breakup",
	]
}

doctype_list_js = {
	"Delivery Trip": "public/js/delivery_trip_list.js",
	"Sales Invoice": "public/js/sales_invoice_list.js",
}

# Loaded on every Desk page (there is no per-report hook for a standard,
# unmodified ERPNext report) -- scopes itself to the Stock Balance report's
# own Valuation Rate column internally, see the file itself.
app_include_js = [
	"/assets/thameen_erp/js/stock_balance_report.js",
]

# Widens nextora_theme's icon-rail sidebar when its own "Show Icon Label"
# setting is on, so an Arabic module name isn't ellipsis-truncated -- see
# the file itself.
app_include_css = [
	"/assets/thameen_erp/css/side_menu.css?v=2",
]

# ---------------------------------------------------------------------------
# Controller overrides
# ---------------------------------------------------------------------------
# Delivery Trip is a class override, not a doc_event. ERPNext's own
# DeliveryTrip.update_status() derives status from `delivery_stops[].visited`
# and runs *before* any doc_event hook, so a hook could never stop it from
# overwriting the cement lifecycle states. Owning the class is the only fix.
override_doctype_class = {
	"Delivery Trip": "thameen_erp.overrides.delivery_trip.ThameenDeliveryTrip",
}

# ---------------------------------------------------------------------------
# Document events
# ---------------------------------------------------------------------------
doc_events = {
	"Vehicle": {
		"validate": "thameen_erp.overrides.vehicle.validate",
		"after_insert": "thameen_erp.overrides.vehicle.after_insert",
		"on_update": [
			"thameen_erp.overrides.vehicle.on_update",
			"thameen_erp.overrides.vehicle_load.vehicle_on_update",
		],
	},
	"Delivery Trip": {
		"on_update": "thameen_erp.overrides.vehicle_load.trip_on_change",
		"on_submit": "thameen_erp.overrides.vehicle_load.trip_after_submit_or_cancel",
		"on_cancel": "thameen_erp.overrides.vehicle_load.trip_after_submit_or_cancel",
		"on_update_after_submit": "thameen_erp.overrides.vehicle_load.trip_after_submit_or_cancel",
	},
	"Driver": {
		"on_update": "thameen_erp.overrides.driver.on_update",
	},
	"Vehicle Log": {
		"validate": "thameen_erp.overrides.vehicle_log.validate",
		"on_submit": "thameen_erp.overrides.vehicle_log.on_submit",
		"on_cancel": "thameen_erp.overrides.vehicle_log.on_cancel",
	},
	"Sales Order": {
		"validate": "thameen_erp.overrides.sales_order.validate",
		"on_submit": "thameen_erp.overrides.sales_order.on_submit",
	},
	"Delivery Note": {
		"validate": "thameen_erp.overrides.delivery_note.validate",
		"on_submit": [
			"thameen_erp.overrides.delivery_note.on_submit",
			"thameen_erp.overrides.vehicle_stock.refresh_vehicle_loads_for_doc",
		],
		"on_cancel": [
			"thameen_erp.overrides.delivery_note.on_cancel",
			"thameen_erp.overrides.vehicle_stock.refresh_vehicle_loads_for_doc",
		],
	},
	"Purchase Order": {
		# before_validate computes the percentage rebate's tracking amount
		# (custom_rebate_amount) -- it never touches item.rate, so order vs.
		# the Expected Rebate calc right after it no longer matters, left as
		# the harmless default.
		"before_validate": "thameen_erp.overrides.purchase_invoice.before_validate",
		"validate": "thameen_erp.overrides.purchase.validate_expected_discount",
		# Direct-from-supplier trips: drop the trip's order link if the PO dies.
		"on_cancel": "thameen_erp.overrides.procurement.purchase_order_on_cancel",
	},
	"Purchase Invoice": {
		# before_validate computes the percentage rebate's tracking amount
		# (custom_rebate_amount) -- it never touches item.rate or any total.
		"before_validate": "thameen_erp.overrides.purchase_invoice.before_validate",
		"validate": "thameen_erp.overrides.purchase.validate_purchase_invoice",
		"on_update": "thameen_erp.overrides.purchase_invoice.on_update",
		"on_submit": [
			"thameen_erp.overrides.purchase.flag_expected_credit_notes",
			"thameen_erp.overrides.purchase.write_back_actual_purchase_price",
			"thameen_erp.overrides.purchase.adjust_rebate_for_return",
			"thameen_erp.overrides.purchase_invoice.on_submit",
		],
		"on_cancel": [
			"thameen_erp.overrides.purchase.reverse_actual_purchase_price",
			"thameen_erp.overrides.purchase.adjust_rebate_for_return",
			"thameen_erp.overrides.purchase_invoice.on_cancel",
		],
		"on_trash": "thameen_erp.overrides.purchase_invoice.on_trash",
	},
	# A Supplier Credit Note's own controller already writes Credit Note
	# Received / Status onto the Purchase Invoice line it settles, on both
	# submit and cancel — this only finishes the job: Outstanding (which it
	# does not compute) and mirroring all three onto the Purchase Order and
	# Purchase Receipt lines too (thameen_erp.overrides.purchase.
	# sync_po_rebate_after_credit_note).
	"Supplier Credit Note": {
		"on_submit": "thameen_erp.overrides.purchase.sync_po_rebate_after_credit_note",
		"on_cancel": "thameen_erp.overrides.purchase.sync_po_rebate_after_credit_note",
	},
	# Direct-from-supplier trips: keep the trip's receipt/order links honest
	# when purchasing cancels something underneath them.
	"Purchase Receipt": {
		# Same percentage-rebate tracking as Purchase Order/Invoice above --
		# before_validate never touches item.rate or any total.
		"before_validate": "thameen_erp.overrides.purchase_invoice.before_validate",
		"on_submit": [
			"thameen_erp.overrides.procurement.link_shortfall_receipt_to_trip",
			"thameen_erp.overrides.vehicle_stock.refresh_vehicle_loads_for_doc",
		],
		"on_cancel": [
			"thameen_erp.overrides.procurement.purchase_receipt_on_cancel",
			"thameen_erp.overrides.vehicle_stock.refresh_vehicle_loads_for_doc",
		],
		"validate": [
			"thameen_erp.overrides.vehicle_stock.validate_vehicle_warehouse_capacity",
			"thameen_erp.overrides.procurement.validate_pickup_receipt_warehouse",
			"thameen_erp.overrides.purchase.validate_purchase_receipt",
		],
	},
	# A vehicle warehouse is the truck, so it cannot hold more than the truck
	# is rated for. The manual Load dialog checked this already; these are the
	# other doors into the same warehouse.
	"Stock Entry": {
		"validate": "thameen_erp.overrides.vehicle_stock.validate_vehicle_warehouse_capacity",
		"on_submit": "thameen_erp.overrides.vehicle_stock.refresh_vehicle_loads_for_doc",
		"on_cancel": "thameen_erp.overrides.vehicle_stock.refresh_vehicle_loads_for_doc",
	},
	"Stock Reconciliation": {
		"validate": "thameen_erp.overrides.vehicle_stock.validate_vehicle_warehouse_capacity",
		"on_submit": "thameen_erp.overrides.vehicle_stock.refresh_vehicle_loads_for_doc",
		"on_cancel": "thameen_erp.overrides.vehicle_stock.refresh_vehicle_loads_for_doc",
	},
	# Belt-and-braces: Stock Ledger Entry after_insert catches everything else
	# (and fires first, in-transaction). The voucher-level hooks above exist
	# because Purchase Receipt in particular can write its stock ledger
	# entries through a path that skips this one.
	"Stock Ledger Entry": {
		"after_insert": "thameen_erp.overrides.vehicle_load.on_stock_ledger_entry",
	},
	"Journal Entry": {
		"validate": "thameen_erp.overrides.fleet_expense.set_cost_center_from_vehicle",
	},
	"Expense Claim": {
		"validate": "thameen_erp.overrides.fleet_expense.set_cost_center_from_vehicle",
	},
	"Sales Invoice": {
		"validate": "thameen_erp.overrides.sales_invoice.validate",
	},
}

# ---------------------------------------------------------------------------
# Scheduled tasks
# ---------------------------------------------------------------------------
scheduler_events = {
	"daily": [
		"thameen_erp.tasks.notify_expiring_vehicle_documents",
		"thameen_erp.tasks.notify_service_due",
		"thameen_erp.tasks.flag_overdue_credit_notes",
	],
	"hourly": [
		"thameen_erp.tasks.sync_vehicle_status",
	],
}

# ---------------------------------------------------------------------------
# Fixtures — only ship what cannot be generated in code
# ---------------------------------------------------------------------------
fixtures = [
	# Roles
	{
		"dt": "Role",
		"filters": [
			[
				"name",
				"in",
				[
					"Fleet Manager",
					"Operation Manager",
					"Sales Approver",
					"Finance Approver",
					"Credit Note Officer",
					"Executive Viewer",
				],
			]
		],
	},

	# Workspaces
	{
		"dt": "Workspace",
		"filters": [
			[
				"name",
				"in",
				[
					"Purchase and Credit Notes",
					"Sales and Delivery",
					"Fleet Management",
					"Executive Dashboard",
				],
			]
		],
	},

	# Custom Fields
	{
		"dt": "Custom Field",
		"filters": [
			[
				"name",
				"in",
				[
					"Purchase Invoice-custom_supplier_credit_note",
					"Purchase Invoice-custom_credit_note_number",
					"Sales Invoice-custom_customer_credit_note",
					"Sales Invoice-custom_credit_note_number",
					"Sales Invoice-custom_return_reason",
				],
			]
		],
	},

	# Print Formats
	{
		"dt": "Print Format",
		"filters": [["name", "in", ["Debit Note", "Tax Credit Note", "Customer Credit Note"]]],
	},

	# Credit Note Types -- a user-extensible master; these two ship as the
	# defaults, matching what used to be the hardcoded Select options.
	{"dt": "Credit Note Type"},

	# Hide per-line discount amounts from Purchase Order, Purchase Invoice,
	# Sales Order, and Delivery Note printouts -- these are tracked internally
	# via reports (Rebate Report, Rebate Ledger, Supplier Credit Note Variance)
	# and should not be customer/supplier-facing.
	{
		"dt": "Property Setter",
		"filters": [
			["doc_type", "in", ["Sales Order Item", "Purchase Order Item", "Purchase Invoice Item", "Delivery Note Item"]],
			["field_name", "in", ["discount_amount", "distributed_discount_amount"]],
			["property", "=", "print_hide"],
		],
	},

	# Add the 91 / 95 octane petrol grades to Vehicle's Fuel Type options.
	{
		"dt": "Property Setter",
		"filters": [
			["doc_type", "=", "Vehicle"],
			["field_name", "=", "fuel_type"],
			["property", "=", "options"],
		],
	},
]


# ---------------------------------------------------------------------------
# Permissions
# ---------------------------------------------------------------------------
permission_query_conditions = {
	"Delivery Trip": "thameen_erp.permissions.delivery_trip_query_conditions",
}

has_permission = {
	"Delivery Trip": "thameen_erp.permissions.delivery_trip_has_permission",
}


# Connections panel: Delivery Trips on Sales Order / Purchase Order, and the
# trip's own downstream documents.
override_doctype_dashboards = {
	"Sales Order": "thameen_erp.dashboards.sales_order_dashboard",
	"Purchase Order": "thameen_erp.dashboards.purchase_order_dashboard",
	"Purchase Invoice": "thameen_erp.dashboards.purchase_invoice_dashboard",
	"Delivery Trip": "thameen_erp.dashboards.delivery_trip_dashboard",
	"Vehicle": "thameen_erp.dashboards.vehicle_dashboard",
}


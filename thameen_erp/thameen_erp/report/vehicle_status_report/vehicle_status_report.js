frappe.query_reports["Vehicle Status Report"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company",
		  default: frappe.defaults.get_user_default("Company") },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select",
		  options: "\nAvailable\nAssigned\nOn Trip\nUnder Maintenance\nOut of Service" },
		{ fieldname: "vehicle_type", label: __("Vehicle Type"), fieldtype: "Select",
		  options: "\nBulk Cement Tanker\nFlatbed Trailer\nTipper\nTrailer Head\nPickup\nForklift\nOther" },
	],
};

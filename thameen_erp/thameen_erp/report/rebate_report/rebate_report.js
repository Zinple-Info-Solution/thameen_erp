frappe.query_reports["Rebate Report"] = {
	filters: [
		{
			fieldname: "view",
			label: __("View"),
			fieldtype: "Select",
			options: ["Supplier Wise", "Invoice Wise", "Credit Note Wise"],
			default: "Supplier Wise",
		},
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
		},
		{
			fieldname: "supplier",
			label: __("Supplier"),
			fieldtype: "Link",
			options: "Supplier",
		},
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
		},
		{
			fieldname: "only_outstanding",
			label: __("Only Suppliers With Outstanding Balance"),
			fieldtype: "Check",
			default: 0,
		},
	],

	formatter: function (value, row, column, data, default_formatter) {
		if (column.fieldname === "credit_notes" && value) {
			return value
				.split(", ")
				.map(
					(name) =>
						`<a href="/app/supplier-credit-note/${encodeURIComponent(name)}" target="_blank">${name}</a>`
				)
				.join(", ");
		}

		// Supplier Wise rows only (they carry "open_lines"; Invoice/Credit
		// Note Wise rows don't) -- drill into Invoice Wise, filtered to
		// this supplier, so the total can be traced to its source invoices.
		const drilldown_fields = ["open_lines", "rebate_due", "received", "outstanding"];
		if (drilldown_fields.includes(column.fieldname) && data && data.open_lines !== undefined && data.supplier) {
			const formatted = default_formatter(value, row, column, data);
			const current_filters = frappe.query_report.get_filter_values() || {};
			const params = new URLSearchParams();
			params.set("view", "Invoice Wise");
			params.set("supplier", data.supplier);
			if (current_filters.company) params.set("company", current_filters.company);
			if (current_filters.from_date) params.set("from_date", current_filters.from_date);
			if (current_filters.to_date) params.set("to_date", current_filters.to_date);
			return `<a href="/app/query-report/Rebate%20Report?${params.toString()}" title="${__(
				"View source invoices and credit notes"
			)}">${formatted}</a>`;
		}

		return default_formatter(value, row, column, data);
	},
};

// Stock Balance's "Valuation Rate" total row sums every row's per-unit rate,
// which is meaningless once rows cover different quantities (ERPNext's
// built-in column total modes are only "sum" or, for Percent columns,
// "mean" -- there is no weighted-average mode). The only number that is
// actually correct for the total row is total stock value / total qty, so
// that column's total is overridden to compute exactly that from this same
// report's own loaded rows, scoped to Stock Balance alone.
(function () {
	const original_report_column_total = frappe.utils.report_column_total;

	frappe.utils.report_column_total = function (values, column, type) {
		if (
			frappe.query_report &&
			frappe.query_report.report_name === "Stock Balance" &&
			column.column.fieldname === "val_rate"
		) {
			const rows = frappe.query_report.data || [];
			let total_value = 0;
			let total_qty = 0;
			rows.forEach((row) => {
				total_value += flt(row.bal_val);
				total_qty += flt(row.bal_qty);
			});
			return total_qty ? total_value / total_qty : null;
		}
		return original_report_column_total(values, column, type);
	};
})();

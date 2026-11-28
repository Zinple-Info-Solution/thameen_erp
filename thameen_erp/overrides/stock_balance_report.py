"""Patches frappe.desk.query_report.run so the Stock Balance report's
server-appended Total row carries a correct, weighted-average Valuation
Rate instead of core's naive per-row sum.

frappe.desk.query_report.add_total_row sums every row's own val_rate,
which is meaningless once rows cover different quantities. The on-screen
grid already shows the right number because the client discards this
appended row entirely and computes its own footer from the loaded data
(see public/js/stock_balance_report.js) -- but CSV/Excel export
(frappe.desk.query_report._export_query) reads this row as-is, with no
such correction, and reaches it by calling `run` as a plain module-level
function rather than through the whitelist dispatch -- so hooks.py's
override_whitelisted_methods (which only intercepts that dispatch) can't
reach it, and a real monkeypatch is needed instead."""

import frappe
from frappe.desk import query_report
from frappe.utils import flt

_original_run = query_report.run


@frappe.whitelist()
@frappe.read_only()
def run(
	report_name,
	filters=None,
	user=None,
	ignore_prepared_report=False,
	custom_columns=None,
	is_tree=False,
	parent_field=None,
	are_default_filters=True,
):
	result = _original_run(
		report_name,
		filters=filters,
		user=user,
		ignore_prepared_report=ignore_prepared_report,
		custom_columns=custom_columns,
		is_tree=is_tree,
		parent_field=parent_field,
		are_default_filters=are_default_filters,
	)

	if report_name == "Stock Balance" and result.get("add_total_row"):
		rows = result.get("result") or []
		columns = result.get("columns") or []
		# Data rows come back as dicts; add_total_row's own appended row is a
		# plain positional list (it builds totals generically, without knowing
		# any report's fieldnames), so it needs the "val_rate" column's index
		# looked up to know which position to correct.
		if len(rows) > 1 and isinstance(rows[-1], list):
			data_rows = [r for r in rows[:-1] if isinstance(r, dict)]
			total_row = rows[-1]
			fieldnames = [c.get("fieldname") if isinstance(c, dict) else c for c in columns]
			if "val_rate" in fieldnames and data_rows:
				idx = fieldnames.index("val_rate")
				total_qty = sum(flt(r.get("bal_qty")) for r in data_rows)
				total_value = sum(flt(r.get("bal_val")) for r in data_rows)
				total_row[idx] = (total_value / total_qty) if total_qty else 0.0

	return result


def apply():
	query_report.run = run

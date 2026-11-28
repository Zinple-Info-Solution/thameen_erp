__version__ = "1.4.1"

# Patches frappe.desk.query_report.run -- see overrides/stock_balance_report.py
# for why this can't be done via hooks.py's override_whitelisted_methods.
from thameen_erp.overrides.stock_balance_report import apply as _apply_stock_balance_report_patch

_apply_stock_balance_report_patch()

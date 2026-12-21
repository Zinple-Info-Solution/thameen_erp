"""Item-wise VAT breakup for the "Thameen Tax Invoice" print format.

ksa_compliance.jinja.get_item_wise_tax_details() has a documented limitation
on ERPNext < 16 (this site runs 15.x): its legacy fallback derives the
per-item breakup from `item_wise_tax_detail`, which is keyed by item_code.
When the same item_code appears on more than one invoice line (e.g. the same
item sold twice at different rates/quantities), ERPNext's own tax engine
collapses both lines' contributions into one entry, and the fallback then
assigns that single combined entry to whichever row matches first -- leaving
every other row with that item_code at 0. This computes the breakup directly
from each item's own net_amount instead, so repeated item codes stay correct.
"""

import json

from frappe.utils import flt


def get_item_wise_vat_breakup(doc):
	breakup = {item.name: {"rate": 0.0, "amount": 0.0} for item in doc.items}

	on_net_total_rate = sum(flt(tax.rate) for tax in doc.taxes if tax.charge_type == "On Net Total")

	for item in doc.items:
		if not item.net_amount:
			continue

		rate = on_net_total_rate
		try:
			item_tax_rate = json.loads(item.item_tax_rate or "{}")
		except (TypeError, ValueError):
			item_tax_rate = {}
		if item_tax_rate:
			rate = sum(flt(v) for v in item_tax_rate.values())

		breakup[item.name] = {
			"rate": rate,
			"amount": flt(item.net_amount) * rate / 100,
		}

	return breakup

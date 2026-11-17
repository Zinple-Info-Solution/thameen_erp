"""QR codes for the Debit Note and Tax Credit Note print formats -- both
informational codes summarising the note, not a ZATCA Phase 2 cryptographic
QR stamp. A real ZATCA QR only applies to documents issued to customers, so
it would matter here (Tax Credit Note is customer-facing) in a way it never
does for the Debit Note (vendor-facing) -- but generating one correctly
means going through ksa_compliance's own e-invoicing pipeline, which this
print format does not attempt."""

import base64
from io import BytesIO

import frappe
import pyqrcode
from frappe.utils import flt, fmt_money


def get_debit_note_qr(doc):
	if isinstance(doc, str):
		doc = frappe.get_doc("Purchase Invoice", doc)

	payload = "\n".join(
		filter(
			None,
			[
				f"Debit Note: {doc.name}",
				f"Supplier: {doc.supplier_name or doc.supplier}",
				f"Date: {doc.posting_date}",
				f"Original Purchase Invoice: {doc.return_against}" if doc.return_against else None,
				f"Credit Note No.: {doc.get('custom_credit_note_number')}"
				if doc.get("custom_credit_note_number")
				else None,
				f"Amount: {fmt_money(abs(doc.grand_total), currency=doc.currency)}",
			],
		)
	)

	qr = pyqrcode.create(payload, encoding="utf-8")
	with BytesIO() as buffer:
		qr.png(buffer, scale=4)
		buffer.seek(0)
		return base64.b64encode(buffer.getvalue()).decode("utf-8")


def get_customer_credit_note_qr(doc):
	if isinstance(doc, str):
		doc = frappe.get_doc("Sales Invoice", doc)

	payload = "\n".join(
		filter(
			None,
			[
				f"Tax Credit Note: {doc.name}",
				f"Customer: {doc.customer_name or doc.customer}",
				f"Date: {doc.posting_date}",
				f"Original Sales Invoice: {doc.return_against}" if doc.return_against else None,
				f"Credit Note No.: {doc.get('custom_credit_note_number')}"
				if doc.get("custom_credit_note_number")
				else None,
				f"Amount: {fmt_money(abs(doc.grand_total), currency=doc.currency)}",
			],
		)
	)

	qr = pyqrcode.create(payload, encoding="utf-8")
	with BytesIO() as buffer:
		qr.png(buffer, scale=4)
		buffer.seek(0)
		return base64.b64encode(buffer.getvalue()).decode("utf-8")


def get_customer_credit_note_print_qr(doc):
	"""Fallback informational QR for the Customer Credit Note's own print
	format -- used only when no return Sales Invoice has been created yet
	(\"Post to General Ledger on Submit\" left unchecked), since there is no
	VAT figure to put in a real ZATCA QR at that point. Once that invoice
	exists, the print format calls get_credit_note_zatca_qr on it instead."""
	if isinstance(doc, str):
		doc = frappe.get_doc("Customer Credit Note", doc)

	currency = frappe.get_cached_value("Company", doc.company, "default_currency")
	payload = "\n".join(
		filter(
			None,
			[
				f"Customer Credit Note: {doc.name}",
				f"Customer: {doc.customer_name or doc.customer}",
				f"Date: {doc.credit_note_date}",
				f"Original Sales Invoice: {doc.sales_invoice}" if doc.sales_invoice else None,
				f"Amount: {fmt_money(flt(doc.total_amount), currency=currency)}",
			],
		)
	)

	qr = pyqrcode.create(payload, encoding="utf-8")
	with BytesIO() as buffer:
		qr.png(buffer, scale=4)
		buffer.seek(0)
		return base64.b64encode(buffer.getvalue()).decode("utf-8")


def get_credit_note_zatca_qr(doc):
	"""The real ZATCA Phase 1 QR (ksa_compliance.jinja.get_zatca_phase_1_qr_for_invoice),
	but with the total and VAT shown positive. ksa_compliance reads grand_total
	and total_taxes_and_charges straight off the document with no notion of a
	return, so calling it directly on a return Sales Invoice would embed a
	negative total in the QR -- anyone scanning it would see a minus sign on
	what is supposed to read as a credit note amount, not a broken invoice.
	Reuses ksa_compliance's own encoder/renderer so the QR format itself stays
	byte-for-byte identical to every other invoice on this site."""
	if isinstance(doc, str):
		doc = frappe.get_doc("Sales Invoice", doc)

	from ksa_compliance.jinja import _format_date, _generate_decoded_string, _generate_qrcode

	phase_1_name = frappe.get_value("ZATCA Phase 1 Business Settings", {"company": doc.company})
	if not phase_1_name:
		return None
	settings = frappe.get_doc("ZATCA Phase 1 Business Settings", phase_1_name)
	if settings.status == "Disabled":
		return None

	timestamp = _format_date(doc.posting_date, doc.posting_time)
	values = [
		doc.company,
		settings.vat_registration_number,
		timestamp,
		abs(doc.grand_total),
		abs(doc.total_taxes_and_charges),
	]
	decoded_string = _generate_decoded_string(values)
	return _generate_qrcode(decoded_string)

# Copyright (c) 2026, Thameen ERP and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_link_to_form


class FreezeBasic(Document):
	def validate(self):
		self._validate_no_duplicate_for_employee()

	def _validate_no_duplicate_for_employee(self):
		"""Only one non-cancelled Freeze Basic may exist per employee at a
		time. Cancelling one frees up the employee for a new one (either a
		fresh document or an amendment of the cancelled one)."""
		clash = frappe.db.get_value(
			"Freeze Basic",
			{
				"name": ("!=", self.name or ""),
				"employee": self.employee,
				"docstatus": ("<", 2),
			},
			"name",
		)
		if not clash:
			return

		frappe.throw(
			_("{0} already has an active Freeze Basic {1}. Cancel it before creating a new one.").format(
				frappe.bold(self.employee), get_link_to_form("Freeze Basic", clash)
			),
			title=_("Duplicate Freeze Basic"),
		)

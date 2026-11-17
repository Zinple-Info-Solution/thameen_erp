frappe.ui.form.on("Customer Credit Note", {
	credit_note_type(frm) {
		if (frm.doc.credit_reason) return;
		frappe.db.get_value("Credit Note Type", frm.doc.credit_note_type, "default_reason").then((r) => {
			if (r.message && r.message.default_reason) {
				frm.set_value("credit_reason", r.message.default_reason);
			}
		});
	},
});

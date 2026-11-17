// Sales returns (credit notes) live in the Customer Credit Note list and the
// Credit Note Taxes Report -- they clutter the ordinary Sales Invoice list,
// so that list defaults to hiding them. Wraps ERPNext's own listview_settings
// (get_indicator/add_fields/onload for bulk Delivery Note & Payment actions)
// instead of replacing it.
(function () {
	const existing = frappe.listview_settings["Sales Invoice"] || {};
	const base_onload = existing.onload;

	existing.onload = function (listview) {
		if (base_onload) base_onload(listview);

		const already_filtered = (listview.filter_area.get() || []).some(
			(f) => f[1] === "is_return"
		);
		if (!already_filtered) {
			listview.filter_area.add(["Sales Invoice", "is_return", "=", 0]);
		}
	};

	frappe.listview_settings["Sales Invoice"] = existing;
})();

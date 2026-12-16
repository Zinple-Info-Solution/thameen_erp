frappe.pages["executive-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Executive Dashboard"),
		single_column: true,
	});

	const dashboard = new ExecutiveDashboard(page);
	dashboard.render();
};

class ExecutiveDashboard {
	constructor(page) {
		this.page = page;
		this.$body = $('<div class="exec-dashboard"></div>').appendTo(page.main);
		this.inject_styles();
		this.add_filters();
		this.page.set_primary_action(__("Refresh"), () => this.render(), "refresh");
	}

	inject_styles() {
		if (document.getElementById("exec-dashboard-styles")) return;
		$(`<style id="exec-dashboard-styles">
			.exec-dashboard { padding: 0 0 2rem 0; }
			.ed-grid { display: grid; gap: var(--margin-md, 12px); }
			.ed-kpis { grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); margin-bottom: 1rem; }
			.ed-card {
				background: var(--card-bg, var(--fg-color));
				border: 1px solid var(--border-color);
				border-radius: var(--border-radius-md, 8px);
				padding: 1rem 1.15rem;
				display: block;
				text-decoration: none !important;
				color: inherit;
				transition: box-shadow .15s ease;
			}
			.ed-card:hover { box-shadow: var(--shadow-sm, 0 1px 4px rgba(0,0,0,.08)); }
			.ed-kpi-label { font-size: var(--text-sm); color: var(--text-muted);
				text-transform: uppercase; letter-spacing: .04em; }
			.ed-kpi-value { font-size: 1.45rem; font-weight: 600; color: var(--text-color);
				margin-top: .25rem; line-height: 1.2; }
			.ed-kpi-sub { font-size: var(--text-sm); color: var(--text-muted); margin-top: .2rem; }
			.ed-pos { color: var(--text-on-green, #2e7d32); }
			.ed-neg { color: var(--text-on-red, #c62828); }
			.ed-panels { grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); }
			.ed-card-title { font-weight: 600; margin-bottom: .85rem; color: var(--text-color); }
			.ed-muted { color: var(--text-muted); }
		</style>`).appendTo(document.head);
	}

	add_filters() {
		this.company = this.page.add_field({
			fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			change: () => this.render(),
		});
		this.from_date = this.page.add_field({
			fieldname: "from_date", label: __("From"), fieldtype: "Date",
			default: frappe.datetime.month_start(),
			change: () => this.render(),
		});
		this.to_date = this.page.add_field({
			fieldname: "to_date", label: __("To"), fieldtype: "Date",
			default: frappe.datetime.get_today(),
			change: () => this.render(),
		});
	}

	render() {
		this.$body.html(`<div class="text-muted p-4">${__("Loading…")}</div>`);
		frappe.call({
			method: "thameen_erp.thameen_erp.page.executive_dashboard.executive_dashboard.get_dashboard_data",
			args: {
				company: this.company.get_value(),
				from_date: this.from_date.get_value(),
				to_date: this.to_date.get_value(),
			},
			callback: ({ message }) => {
				if (!message) return;
				this.$body.empty();
				this.render_kpis(message);
				this.render_panels(message);
			},
		});
	}

	render_panels(d) {
		const $grid = $('<div class="ed-grid ed-panels"></div>').appendTo(this.$body);

		panel($grid, __("Sales vs Purchase"), bar_chart(
			d.monthly.map((m) => ({ label: m.month, value: flt(m.sales), secondary: flt(m.purchase) }))
		));

		panel($grid, __("Vehicle Status"), donut_chart(
			Object.entries(d.vehicle_status.counts).map(([status, count]) => ({ label: status, value: count }))
		));
	}

	render_kpis(d) {
		const tiles = [
			{
				label: __("Sales"), link: d.sales.report_link,
				value: format_currency(d.sales.invoiced),
				sub: __("{0} outstanding", [format_currency(d.sales.outstanding)]),
			},
			{
				label: __("Purchase"), link: d.purchase.report_link,
				value: format_currency(d.purchase.invoiced),
				sub: __("{0} outstanding", [format_currency(d.purchase.outstanding)]),
			},
			{
				label: __("Inventory"), link: d.inventory.report_link,
				value: format_number(d.inventory.yard_qty + d.inventory.vehicle_qty, null, 2),
				sub: __("{0} in yard · {1} on vehicles", [
					format_number(d.inventory.yard_qty, null, 0),
					format_number(d.inventory.vehicle_qty, null, 0),
				]),
			},
			{
				label: __("Vehicle Status"), link: d.vehicle_status.report_link,
				value: d.vehicle_status.total,
				sub: Object.entries(d.vehicle_status.counts)
					.map(([k, v]) => `${__(k)}: ${v}`).join(" · "),
			},
			{
				label: __("Trips"), link: d.trips.report_link,
				value: d.trips.total,
				sub: __("{0} completed · {1} in transit · {2} POD pending", [
					d.trips.completed, d.trips.in_transit, d.trips.pod_pending,
				]),
			},
			{
				label: __("Supplier Rebates & Credit Notes"), link: d.rebates.report_link,
				value: format_currency(d.rebates.outstanding),
				sub: __("{0} rebate due · {1} credit notes", [
					format_currency(d.rebates.rebate_due), d.rebates.credit_notes,
				]),
			},
			{
				label: __("Receivable"), link: d.balances.receivable_link,
				value: format_currency(d.balances.receivable),
				sub: __("Customer balances outstanding"),
			},
			{
				label: __("Payable"), link: d.balances.payable_link,
				value: format_currency(d.balances.payable),
				sub: __("Supplier balances outstanding"),
			},
			{
				label: __("Bank & Cash"), link: d.bank_cash.report_link,
				value: format_currency(d.bank_cash.balance),
				sub: __("As of {0}", [frappe.datetime.str_to_user(d.filters.to_date)]),
				cls: d.bank_cash.balance >= 0 ? "ed-pos" : "ed-neg",
			},
		];

		const html = tiles.map((t) => `
			<a class="ed-card" href="${t.link}">
				<div class="ed-kpi-label">${t.label}</div>
				<div class="ed-kpi-value ${t.cls || ""}">${t.value}</div>
				${t.sub ? `<div class="ed-kpi-sub">${t.sub}</div>` : ""}
			</a>`).join("");

		$(`<div class="ed-grid ed-kpis">${html}</div>`).appendTo(this.$body);
	}
}

// ---------------------------------------------------------------------------
// Chart helpers — identical to thameen_erp/page/fleet_dashboard/fleet_dashboard.js.
// Generic and theme-aware (no fleet-specific logic), so reused verbatim rather
// than duplicated with modifications.
// ---------------------------------------------------------------------------

function panel($parent, title, body_html) {
	$(`<div class="ed-card" style="text-decoration:none">
		<div class="ed-card-title">${title}</div>
		${body_html}
	</div>`).appendTo($parent);
}

function empty_state(message) {
	return `<div class="ed-muted text-center" style="padding:2rem 0">${message}</div>`;
}

function bar_chart(rows, horizontal = false) {
	if (!rows || !rows.length) return empty_state(__("No data in this period."));

	const W = 480, H = 220, pad = { t: 12, r: 12, b: 34, l: 52 };
	const max = Math.max(...rows.map((r) => r.value), 1);
	const innerW = W - pad.l - pad.r;
	const innerH = H - pad.t - pad.b;
	const step = innerW / rows.length;
	const barW = Math.min(step * 0.6, 46);

	const gridlines = [0, 0.25, 0.5, 0.75, 1].map((f) => {
		const y = pad.t + innerH * (1 - f);
		return `<line x1="${pad.l}" y1="${y}" x2="${W - pad.r}" y2="${y}"
			stroke="var(--border-color)" stroke-width="1" ${f ? 'stroke-dasharray="3 3"' : ""}/>
			<text x="${pad.l - 8}" y="${y + 4}" text-anchor="end"
			font-size="10" fill="var(--text-muted)">${format_number(max * f, null, 0)}</text>`;
	}).join("");

	const bars = rows.map((r, i) => {
		const h = Math.max((r.value / max) * innerH, r.value > 0 ? 2 : 0);
		const x = pad.l + step * i + (step - barW) / 2;
		const y = pad.t + innerH - h;
		const label = String(r.label).length > 10 ? String(r.label).slice(0, 9) + "…" : r.label;
		return `
			<rect x="${x}" y="${y}" width="${barW}" height="${h}" rx="3"
				fill="var(--blue-500, #2490ef)" opacity="0.9">
				<title>${frappe.utils.escape_html(String(r.label))}: ${format_currency(r.value)}${
					r.secondary != null ? ` · ${format_currency(r.secondary)}` : ""}</title>
			</rect>
			<text x="${x + barW / 2}" y="${H - pad.b + 16}" text-anchor="middle"
				font-size="10" fill="var(--text-muted)">${frappe.utils.escape_html(String(label))}</text>`;
	}).join("");

	return `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img"
		aria-label="${__("Bar chart")}">${gridlines}${bars}</svg>`;
}

function donut_chart(rows) {
	const data = (rows || []).filter((r) => r.value > 0);
	if (!data.length) return empty_state(__("No vehicles recorded."));

	const palette = {
		Available: "var(--green-500, #28a745)",
		Assigned: "var(--blue-500, #2490ef)",
		"On Trip": "var(--purple-500, #7c4dff)",
		"Under Maintenance": "var(--orange-500, #f5a623)",
		"Out of Service": "var(--red-500, #e24c4c)",
	};

	const total = data.reduce((s, r) => s + r.value, 0);
	const cx = 110, cy = 110, r = 82, thickness = 26;
	let angle = -Math.PI / 2;

	const arcs = data.map((row, i) => {
		const sweep = (row.value / total) * Math.PI * 2;
		const end = angle + sweep;
		const large = sweep > Math.PI ? 1 : 0;
		const p = (rad, radius) => [cx + Math.cos(rad) * radius, cy + Math.sin(rad) * radius];
		const [x1, y1] = p(angle, r);
		const [x2, y2] = p(end, r);
		angle = end;
		return `<path d="M ${x1} ${y1} A ${r} ${r} 0 ${large} 1 ${x2} ${y2}"
			fill="none" stroke="${palette[row.label] || "var(--gray-400, #9ea7ad)"}"
			stroke-width="${thickness}" stroke-linecap="butt">
			<title>${frappe.utils.escape_html(String(row.label))}: ${row.value}</title></path>`;
	}).join("");

	const legend = data.map((row) => `
		<div style="display:flex;align-items:center;gap:.5rem;font-size:var(--text-sm);margin:.2rem 0">
			<span style="width:10px;height:10px;border-radius:2px;display:inline-block;
				background:${palette[row.label] || "var(--gray-400, #9ea7ad)"}"></span>
			<span>${frappe.utils.escape_html(String(row.label))}</span>
			<span class="ed-muted" style="margin-left:auto">${row.value}</span>
		</div>`).join("");

	return `<div style="display:flex;gap:1rem;align-items:center;flex-wrap:wrap">
		<svg viewBox="0 0 220 220" width="200" role="img" aria-label="${__("Vehicle status")}">
			${arcs}
			<text x="110" y="105" text-anchor="middle" font-size="26" font-weight="600"
				fill="var(--text-color)">${total}</text>
			<text x="110" y="126" text-anchor="middle" font-size="11"
				fill="var(--text-muted)">${__("vehicles")}</text>
		</svg>
		<div style="flex:1;min-width:150px">${legend}</div>
	</div>`;
}

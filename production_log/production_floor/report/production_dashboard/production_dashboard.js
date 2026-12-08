// Copyright (c) 2026, VCL and contributors
// For license information, please see license.txt
// Production Dashboard: production read from the photographed sheets, any date range. Read only.

frappe.query_reports["Production Dashboard"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -7), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -1), reqd: 1 },
		{
			fieldname: "group_by",
			label: __("Show by"),
			fieldtype: "Select",
			options: ["Area", "Day", "Station", "Shift", "Stage", "Machine", "Operator", "Customer", "Line"],
			default: "Area",
		},
		{
			fieldname: "area",
			label: __("Area"),
			fieldtype: "Select",
			options: ["", "Carton", "Computer Paper", "ETR", "Label", "Offset", "Mono Boxes", "Ruling",
				"Folding / Inserts / Packing", "General Stationery", "Stores - Inks", "Finished Goods"],
		},
		{ fieldname: "station", label: __("Station"), fieldtype: "Data" },
		{ fieldname: "shift", label: __("Shift"), fieldtype: "Select", options: ["", "Day", "Night"] },
		{
			fieldname: "stage",
			label: __("Stage"),
			fieldtype: "Select",
			options: ["", "Folding", "Inserting", "Cover printing", "Transfers", "Packing", "Ruling", "Machine job", "Other"],
		},
		{ fieldname: "machine", label: __("Machine"), fieldtype: "Data" },
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: ["", "Approved", "Pending", "Duplicate", "Rejected"],
			description: __("Blank shows every line except rejected ones."),
		},
	],

	formatter: function (value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (!data) return value;
		if (column.fieldname === "status" && data.status) {
			const colour = data.status.indexOf("override") > -1 ? "#C0392B"
				: { Approved: "#1B7A45", Pending: "#B86B00", Duplicate: "#8A909E", Rejected: "#C0392B" }[data.status];
			if (colour) value = `<span style="color:${colour};font-weight:600">${value}</span>`;
		}
		if (column.fieldname === "pending" && data.pending) value = `<b style="color:#B86B00">${value}</b>`;
		if (column.fieldname === "overrides" && data.overrides) value = `<b style="color:#C0392B">${value}</b>`;
		return value;
	},
};

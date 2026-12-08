// Copyright (c) 2026, VCL and contributors
// For license information, please see license.txt
// Production Dashboard: posted production (exercise books, ruling, machine jobs, CP into stores), any date range. Read only.

frappe.query_reports["Production Dashboard"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -7), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -1), reqd: 1 },
		{
			fieldname: "group_by",
			label: __("Show by"),
			fieldtype: "Select",
			options: ["Area", "Day", "Stage", "Machine", "Operator", "Product", "Shift", "Entry"],
			default: "Area",
		},
		{
			fieldname: "area",
			label: __("Area"),
			fieldtype: "Select",
			options: ["", "Exercise books", "Ruling", "Computer", "Offset", "Carton", "Labels", "Monobox", "Reel to Reel"],
		},
		{
			fieldname: "stage",
			label: __("Stage"),
			fieldtype: "Select",
			options: ["", "Cover printing", "Folding", "Inserting", "Packing", "Ruling", "Machine job", "Received into stores"],
		},
		{ fieldname: "shift", label: __("Shift"), fieldtype: "Select", options: ["", "Day", "Night"] },
		{ fieldname: "machine", label: __("Machine"), fieldtype: "Data" },
		{ fieldname: "operator", label: __("Operator"), fieldtype: "Data" },
		{ fieldname: "product", label: __("Product / job"), fieldtype: "Data" },
		{
			fieldname: "chart_unit",
			label: __("Chart unit"),
			fieldtype: "Select",
			options: ["", "books", "covers", "folds", "sets", "reams", "cartons", "pcs", "sheets", "metres", "reels", "kg"],
			description: __("Blank charts the unit used most in the range."),
		},
	],

	formatter: function (value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && column.fieldname === "not_posted" && data.not_posted) value = `<b style="color:#B86B00">${value}</b>`;
		return value;
	},
};

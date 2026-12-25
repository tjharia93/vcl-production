// The usual way in: one button that opens today's sheet, making it if it is not there yet.
frappe.listview_settings['Carton Day Sheet'] = {
	add_fields: ['status', 'is_test'],
	hide_name_column: true,
	get_indicator: (doc) => (doc.is_test ? ['Test', 'orange', 'is_test,=,1'] : doc.status === 'Closed' ? ['Closed', 'green', 'status,=,Closed'] : ['Open', 'blue', 'status,=,Open']),
	onload(list) {
		const open = (is_test) => () =>
			frappe.call({ method: 'production_log.production_floor.carton_sheet.api', type: 'POST', args: { action: 'open', shift: 'Day', is_test }, freeze: true }).then((r) => r.message && frappe.set_route('Form', 'Carton Day Sheet', r.message.name));
		list.page.add_inner_button(__("Today's sheet"), open(0));
		list.page.add_inner_button(__('Practice sheet'), open(1));
	},
};

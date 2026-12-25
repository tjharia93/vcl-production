# Copyright (c) 2026, VCL and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from production_log.production_floor.carton_sheet import set_key, validate_sheet


class CartonDaySheet(Document):
	def before_insert(self):
		set_key(self)

	def validate(self):
		validate_sheet(self)

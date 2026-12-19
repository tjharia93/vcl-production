import frappe
from frappe.model.document import Document
from frappe.utils import cint, flt

from production_log.job_card_tracking.die_press_rules import press_from_die_number

# Gear tooth pitch: 1/8" = 3.175 mm. Cylinder repeat = teeth × pitch.
TOOTH_PITCH_MM = 3.175


class Dies(Document):
	"""
	Dies DocType for managing printing die specifications.

	This DocType stores master data for printing dies including dimensions,
	printing configuration, material specifications, and associated orders.
	Used for auto-populating label specifications in Customer Product Specification.
	
	Die numbers are auto-generated using naming series format: DIE-00001, DIE-00002, etc.
	"""

	def validate(self):
		"""Main validation method called before saving."""
		self.validate_dimensions()
		self.set_die_name()
		self.set_setup_status()
		self.set_press()

	def validate_dimensions(self):
		"""Validate that length and width are positive values."""
		if self.length and self.length <= 0:
			frappe.throw("Length must be greater than zero.")

		if self.width and self.width <= 0:
			frappe.throw("Width must be greater than zero.")

	def set_die_name(self):
		"""Derive the Die Name label — "L:70 W:45" — from the dimensions.

		die_size is free text and inconsistent across the master: some records
		read "45 x 70" (width first), others "60 x 20" (length first), a few
		carry units or a shape. This field is the one that can be trusted,
		which is why it is derived here rather than typed.

		Custom Field (fixtures/custom_field.json), so guard on the field
		existing — a site whose fixtures have not synced yet must still save.
		"""
		if not self.meta.has_field("custom_die_name"):
			return

		self.custom_die_name = get_die_name(
			self.length, self.width, self.across_ups, self.round_ups, self.teeth
		)


	def set_press(self):
		"""Fill Press from a KDO-/PRO- die number when it is left empty."""
		if self.meta.has_field("press") and not self.press:
			self.press = press_from_die_number(self.die_number)

	def set_setup_status(self):
		"""Derive Setup Status so the list can be filtered on it.

		Stored rather than computed in the list view alone, because the point
		of it is to filter and report: "show me every die that cannot be
		planned". Recomputed on every save, so it cannot drift.
		"""
		if not self.meta.has_field("custom_setup_status"):
			return

		self.custom_setup_status = get_setup_status(
			self.length, self.across_ups, self.round_ups, self.teeth
		)


def get_setup_status(length, across_ups, round_ups, teeth):
	"""Ready / Incomplete / Check Cylinder.

	Check Cylinder means the numbers contradict each other: the rows around
	the cylinder need more than the repeat the teeth allow, so teeth, round
	ups or the dimensions are wrong. Eight dies were in this state when the
	field was introduced.
	"""
	length, teeth = flt(length), flt(teeth)
	across_ups, round_ups = cint(across_ups), cint(round_ups)

	if teeth > 0 and round_ups > 0 and round_ups * length > teeth * TOOTH_PITCH_MM + 0.05:
		return "Check Cylinder"
	if not across_ups or not round_ups or not teeth:
		return "Incomplete"
	return "Ready"


def get_die_name(length, width, across_ups=0, round_ups=0, teeth=0):
	"""Return "L70 W45 · 4×4 up · 92T" — size, how it runs, which cylinder.

	Size alone does not identify a die: nine of the 86 are 60 × 20, five are
	66 × 66, five are 32 × 32 — 56 records shared a size-only name. Adding ups
	and teeth makes 84 of 86 unique. Parts that are not set drop out rather
	than reading "0", so a die with no cylinder yet is "L60 W20 · 5 up".
	"""
	length, width, teeth = flt(length), flt(width), flt(teeth)
	across_ups, round_ups = cint(across_ups), cint(round_ups)

	def fmt(value):
		return f"{value:g}"

	parts = []
	if length > 0 or width > 0:
		parts.append(f"L{fmt(length)} W{fmt(width)}")
	if across_ups > 0 and round_ups > 0:
		parts.append(f"{across_ups}×{round_ups} up")
	elif across_ups > 0:
		parts.append(f"{across_ups} up")
	elif round_ups > 0:
		parts.append(f"{round_ups} round")
	if teeth > 0:
		parts.append(f"{fmt(teeth)}T")

	return " · ".join(parts)

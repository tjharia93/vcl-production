"""Builds the live stand-ins for the Carton Day Sheet from this app's own source.

The live site runs the sheet from Server and Client Scripts until this app is deployed. They are
generated here so there is one source. Usage: python3 scripts/transitional/build_carton_sheet.py <out dir>
"""
import ast
import json
import pathlib
import sys
import textwrap

ROOT = pathlib.Path(__file__).resolve().parents[2] / "production_log" / "production_floor"
HEAD = "# Generated from vcl-production: production_log/production_floor/carton_sheet.py. Do not edit here.\n# Remove once that version of the app is deployed.\n"
TAIL = '''
if frappe.form_dict.get("action") == "versions":
	# Fingerprints of the live scripts, to compare with what this file builds.
	cs_gate()
	frappe.response["message"] = [[x[0], x[1]] for x in frappe.db.sql("select name, md5(script) from `tabClient Script` where dt = 'Carton Day Sheet' union all select name, md5(script) from `tabServer Script` where name like 'VCL Carton Sheet%%'")]
else:
	frappe.response["message"] = cs_main()
'''
METHOD = "production_log.production_floor.carton_sheet.api"


def only(src, names):
	"""Just the named functions, in file order: the two event scripts need very little of the module."""
	return "\n\n".join(ast.get_source_segment(src, n) for n in ast.parse(src).body if getattr(n, "name", None) in names) + "\n"


def event(body, call):
	"""An event script's functions cannot see its own top-level names, so everything sits in one function."""
	return HEAD + "def on_event(doc):\n" + textwrap.indent(body + "\n" + call, "\t") + "\n\non_event(doc)\n"


def build():
	src = (ROOT / "carton_sheet.py").read_text()
	shared = src.split("# --- SHARED START ---\n")[1].split("# --- SHARED END ---")[0]
	folder = ROOT / "doctype" / "carton_day_sheet"
	return {
		"api.py": HEAD + shared + TAIL,
		"validate.py": event("cs_flt = frappe.utils.flt\n\n" + only(shared, ("cs_minutes", "cs_station", "validate_sheet")), "validate_sheet(doc)"),
		"key.py": event(only(shared, ("set_key",)), "set_key(doc)"),
		"form.js": (folder / "carton_day_sheet.js").read_text().replace(METHOD, "vcl_carton_sheet"),
		"list.js": (folder / "carton_day_sheet_list.js").read_text().replace(METHOD, "vcl_carton_sheet"),
	}


def doctypes():
	out = []
	for name in ("carton_run", "carton_stop", "carton_queue_count", "carton_day_sheet"):
		d = json.loads((ROOT / "doctype" / name / (name + ".json")).read_text())
		out.append(d)
	return out


if __name__ == "__main__":
	out = pathlib.Path(sys.argv[1])
	out.mkdir(parents=True, exist_ok=True)
	for name, text in build().items():
		(out / name).write_text(text)
	(out / "doctypes.json").write_text(json.dumps(doctypes(), indent=1))

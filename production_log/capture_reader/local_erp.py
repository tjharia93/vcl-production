"""The ERPNext side of reader.py / learn.py, served in-process instead of over HTTP.

reader.py talks to ERPNext through three calls on an `Erp` object: call() an API method, rows() a list,
file() a photo. On vcl-intranet those are HTTP requests made as Tanuj. Here they run inside the site as the
service user, so the reading code is unchanged and the Server Script "Capture Reader API" stays the one
place that claims captures and files readings: the server and vcl-intranet cannot both read the same capture.
"""
import json
from urllib.parse import unquote, urlparse

import frappe


class LocalErp:
	def call(self, method, **a):
		"""Run an API Server Script (capture_reader, production_logs) as if it were posted to /api/method/<method>."""
		from frappe.handler import execute_cmd

		form = frappe._dict({k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in a.items()})
		saved_form = frappe.local.form_dict
		frappe.local.form_dict = form
		frappe.local.response["message"] = None
		try:
			out = execute_cmd(method)
			msg = out if out is not None else frappe.local.response.get("message")
			# A claim must be visible to every other worker (and to vcl-intranet) at once, not at the end of the job.
			frappe.db.commit()
		finally:
			frappe.local.form_dict = saved_form
		# Same plain JSON types the HTTP reader got (dates as strings, no frappe._dict).
		return json.loads(frappe.as_json(msg))

	def rows(self, doctype, fields, filters=None, limit=500):
		return json.loads(frappe.as_json(frappe.get_all(doctype, fields=fields, filters=filters or [], limit_page_length=limit)))

	def file(self, path):
		url = unquote(urlparse(path).path)
		name = frappe.db.get_value("File", {"file_url": url}, "name")
		if not name:
			raise RuntimeError("photo not found: %s" % path)
		f = frappe.get_doc("File", name)
		try:
			with open(f.get_full_path(), "rb") as fh:
				return fh.read()
		except OSError:
			content = f.get_content()  # files kept off local disk
			if isinstance(content, str):
				raise RuntimeError("photo %s did not come back as an image" % path)
			return content

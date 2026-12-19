"""Moved to the sales backend: vcl_sales_dashboard.selling.printed_cp (Tanuj 19/12/2026).

The printed computer paper pop-up, its rules and its Item fields now live in the vcl_sales app.
These two forwards answer a browser that still holds the old script after the deploy; remove
them once a release has gone by.
"""
import frappe


@frappe.whitelist()
def context(item_code, party_type=None, party=None, price_list=None):
	from vcl_sales_dashboard.selling.printed_cp import context as moved
	return moved(item_code, party_type=party_type, party=party, price_list=price_list)


@frappe.whitelist(methods=["POST"])
def create_item(payload):
	from vcl_sales_dashboard.selling.printed_cp import create_item as moved
	return moved(payload)

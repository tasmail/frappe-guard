"""The stock `/login` page: the public site key goes into its head, where `guard.js` and `login.js` read it.

The key is put in the page, never fetched by a request (a fetch counts against the edge limit). The two scripts are added to that
page only, so no other page of the site loads them.
"""

import json

import frappe

from frappe_guard import config

SCRIPTS = ["/assets/frappe_guard/js/guard.js", "/assets/frappe_guard/js/login.js"]
# the forms of the stock page that send the three guarded commands: the provider script loads on the first touch of one
FORMS = ".form-signup, .form-forgot, .form-login-with-email-link"


def update_website_context(context):
	"""Registered in `update_website_context`; an error here would break the login page, so it only logs."""
	try:
		if (getattr(frappe.local, "path", "") or "").strip("/") != "login":
			return None
		key = config.site_key()
		if not key:
			return None
		settings = json.dumps({"siteKey": key, "selector": FORMS}).replace("<", "\\u003c")
		return {
			"head_html": f"{context.get('head_html') or ''}<script>window.FRAPPE_GUARD={settings};</script>",
			# a new list: the one in the context may be the cached list of the hooks, shared by every page
			"web_include_js": [*(context.get("web_include_js") or []), *SCRIPTS],
		}
	except Exception:  # noqa: BLE001  the page must render without the guard rather than not at all
		frappe.logger("frappe_guard").error("the login page context could not be made", exc_info=True)
		return None

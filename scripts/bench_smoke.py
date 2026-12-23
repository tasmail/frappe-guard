"""A smoke test of the app on a real site (CI, once per supported Frappe): `python scripts/bench_smoke.py <base url> <site>`.

The site has a site key, no secret and `guard_mode` = `enforce`, so a guarded guest request is refused as not configured.
Standard library only.
"""

import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE, SITE = sys.argv[1], sys.argv[2]
REFUSAL = "The check of the form is not configured"
GUARDED = {
	"frappe.core.doctype.user.user.sign_up": {
		"email": "smoke@example.com",
		"full_name": "Smoke",
		"redirect_to": "",
	},
	"frappe.core.doctype.user.user.reset_password": {"user": "smoke@example.com"},
	"frappe.www.login.send_login_link": {"email": "smoke@example.com"},
	"frappe.www.contact.send_message": {"sender": "smoke@example.com", "message": "smoke"},
}


def fetch(path: str, form: dict | None = None) -> tuple[int, str]:
	data = urllib.parse.urlencode(form).encode() if form is not None else None
	request = urllib.request.Request(BASE + path, data=data, headers={"Host": SITE})
	try:
		with urllib.request.urlopen(request, timeout=60) as response:
			return response.status, response.read().decode()
	except urllib.error.HTTPError as error:
		return error.code, error.read().decode()


def refused(method: str, form: dict) -> bool:
	status, body = fetch(f"/api/method/{method}", form)
	print(method, status)
	return status >= 400 and REFUSAL in body


status, page = fetch("/login")
assert status == 200, status
assert 'window.FRAPPE_GUARD={"siteKey": "ci-site-key"' in page, "the site key is not in the login page"
for wanted in (
	"/assets/frappe_guard/js/guard.js",
	"/assets/frappe_guard/js/login.js",
	'<form class="form-signin form-signup',
	'<form class="form-signin form-forgot',
	'<form class="form-signin form-login-with-email-link',
):
	assert wanted in page, f"{wanted} is not in the login page"
for script in ("guard.js", "login.js"):
	assert fetch(f"/assets/frappe_guard/js/{script}")[0] == 200, script

assert fetch("/api/method/ping")[0] == 200
for method, form in GUARDED.items():
	assert refused(method, form), f"{method} was not refused in enforce"
# the same request as a `cmd` call, the way the login page sends it
status, body = fetch("/", {"cmd": "frappe.www.login.send_login_link", "email": "smoke@example.com"})
assert status >= 400 and REFUSAL in body, "the cmd call was not refused in enforce"

subprocess.run(["bench", "--site", SITE, "set-config", "guard_mode", "monitor"], check=True)
for method, form in GUARDED.items():
	assert not refused(method, form), f"{method} was refused in monitor"
print(json.dumps({"ok": True}))

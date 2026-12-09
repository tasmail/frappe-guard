import importlib
import json
import re
from pathlib import Path

from frappe_guard import actions, hooks, website

JS = Path(__file__).resolve().parent.parent / "frappe_guard" / "public" / "js"


def page(frappe_stub, path="login", key="KEY"):
	frappe_stub.local.path = path
	if key is not None:
		frappe_stub.conf["guard_recaptcha_site_key"] = key


def settings_of(update):
	html = update["head_html"]
	assert html.startswith("<script>window.FRAPPE_GUARD=") and html.endswith(";</script>")
	return json.loads(html[len("<script>window.FRAPPE_GUARD=") : -len(";</script>")])


def test_the_login_page_gets_the_site_key_and_the_forms_to_watch(frappe_stub):
	page(frappe_stub)
	settings = settings_of(website.update_website_context({}))
	assert settings == {"siteKey": "KEY", "selector": website.FORMS}
	for form in ("form-signup", "form-forgot", "form-login-with-email-link"):
		assert "." + form in website.FORMS


def test_the_existing_head_html_is_kept_and_a_slash_or_html_suffix_of_the_route_is_the_same_page(frappe_stub):
	page(frappe_stub, path="/login/")
	update = website.update_website_context({"head_html": "<meta name='x'>"})
	assert update["head_html"].startswith("<meta name='x'><script>")


def test_no_other_page_gets_the_key_or_the_scripts(frappe_stub):
	for path in ("", "index", "contact", "login-help", "shop/login", None):
		page(frappe_stub, path=path)
		assert website.update_website_context({}) is None
	del frappe_stub.local.path  # a Frappe that does not set the path: no key, no error
	assert website.update_website_context({}) is None


def test_a_site_without_a_key_changes_nothing(frappe_stub):
	page(frappe_stub, key=None)
	assert website.update_website_context({}) is None
	frappe_stub.conf["guard_recaptcha_site_key"] = ["not", "a", "string"]
	assert website.update_website_context({}) is None


def test_the_key_cannot_close_the_script_tag(frappe_stub):
	page(frappe_stub, key="</script><script>alert(1)</script>")
	update = website.update_website_context({})
	assert update["head_html"].count("<script>") == 1 and update["head_html"].count("</script>") == 1
	assert settings_of(update)["siteKey"] == "</script><script>alert(1)</script>"


def test_an_error_does_not_break_the_page_and_is_logged(frappe_stub, monkeypatch):
	page(frappe_stub)
	monkeypatch.setattr(website.config, "site_key", lambda: 1 / 0)
	assert website.update_website_context({}) is None
	assert frappe_stub.log.levels == ["error"]


def test_the_login_page_gets_the_two_scripts_in_a_new_list_and_after_the_ones_it_has(frappe_stub):
	page(frappe_stub)
	shared = ["website_script.js"]
	update = website.update_website_context({"web_include_js": shared})
	assert update["web_include_js"] == ["website_script.js", *website.SCRIPTS]
	assert shared == ["website_script.js"]  # the list of the hooks is cached and shared: it is never changed
	assert website.update_website_context({})["web_include_js"] == website.SCRIPTS
	assert [link.rsplit("/", 1)[1] for link in website.SCRIPTS] == [
		"guard.js",
		"login.js",
	]  # the order matters
	for link in website.SCRIPTS:
		assert link.startswith("/assets/frappe_guard/js/") and (JS / link.rsplit("/", 1)[1]).is_file()


def test_the_app_adds_its_scripts_to_no_other_page_through_the_hooks():
	assert not hasattr(hooks, "web_include_js")
	assert hooks.update_website_context == ["frappe_guard.website.update_website_context"]
	module, function = hooks.update_website_context[0].rsplit(".", 1)
	assert callable(getattr(importlib.import_module(module), function))


def test_the_commands_of_login_js_are_the_default_map_without_the_contact_form():
	source = (JS / "login.js").read_text()
	block = source[source.index("var ACTIONS = {") :].split("};", 1)[0]
	in_script = dict(re.findall(r'"([\w.]+)": "(\w+)"', block))
	expected = {method: action for method, action in actions.DEFAULT_MAP.items() if action != "contact"}
	assert in_script == expected

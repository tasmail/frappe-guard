import importlib
import sys
import types

import pytest

from frappe_guard import wiki_role


class Role:
	def __init__(self, roles, fields):
		self.roles, self.fields, self.saved = roles, fields, 0

	def update(self, fields):
		self.fields.update(fields)
		return self

	def insert(self, ignore_permissions=False):
		self.roles[self.fields["role_name"]] = self
		self.saved += 1

	def save(self, ignore_permissions=False):
		self.saved += 1


@pytest.fixture
def roles(frappe_stub, monkeypatch):
	"""The roles of a site with Wiki 3, by name."""
	roles = {"Guest": Role({}, {"user_type": "Website User"})}  # and the user Guest, under its own name
	db = types.SimpleNamespace(
		exists=lambda doctype, name: name in roles,
		get_value=lambda doctype, name, field: roles[name].fields[field],
		set_value=lambda doctype, name, field, value: roles[name].update({field: value}).save(),
	)
	monkeypatch.setattr(frappe_stub, "db", db, raising=False)
	monkeypatch.setattr(
		frappe_stub,
		"get_doc",
		lambda *args: Role(roles, args[0]) if isinstance(args[0], dict) else roles[args[1]],
		raising=False,
	)
	monkeypatch.setattr(frappe_stub, "get_installed_apps", lambda: ["frappe", "wiki", "frappe_guard"])
	monkeypatch.setitem(sys.modules, "wiki", types.SimpleNamespace(__version__="3.7.0"))
	return roles


def test_the_hook_runs_before_the_patches_of_a_migration():
	hooks = importlib.import_module("frappe_guard.hooks")
	assert hooks.before_migrate == ["frappe_guard.wiki_role.keep_off_desk"]


def test_the_role_is_made_without_desk_access_before_wiki_makes_it(roles):
	wiki_role.keep_off_desk()
	assert roles["Wiki User"].fields == {"doctype": "Role", "role_name": "Wiki User", "desk_access": 0}


def test_a_role_with_desk_access_loses_it_once(roles):
	role = roles["Wiki User"] = Role(roles, {"desk_access": 1})
	wiki_role.keep_off_desk()
	wiki_role.keep_off_desk()
	assert role.fields["desk_access"] == 0
	assert role.saved == 1


def test_guest_of_a_site_migrated_without_the_hook_is_a_website_user_again(roles):
	guest = roles["Guest"]
	guest.fields["user_type"] = "System User"
	wiki_role.keep_off_desk()
	wiki_role.keep_off_desk()
	assert guest.fields["user_type"] == "Website User"
	assert guest.saved == 1


def test_wiki_2_is_left_alone(roles, monkeypatch):
	monkeypatch.setitem(sys.modules, "wiki", types.SimpleNamespace(__version__="2.0.0"))
	roles["Guest"].fields["user_type"] = "System User"
	wiki_role.keep_off_desk()
	assert list(roles) == ["Guest"]
	assert roles["Guest"].fields["user_type"] == "System User"


def test_a_site_without_wiki_is_left_alone(roles, frappe_stub, monkeypatch):
	monkeypatch.setattr(frappe_stub, "get_installed_apps", lambda: ["frappe", "frappe_guard"])
	roles["Guest"].fields["user_type"] = "System User"
	wiki_role.keep_off_desk()
	assert list(roles) == ["Guest"]
	assert roles["Guest"].fields["user_type"] == "System User"

"""The check of `frappe_guard.wiki_role` on a real site, run by CI on a Frappe 15 and a Frappe 16 bench.

    cd sites && ../env/bin/python <path>/scripts/bench_wiki_role.py <site>

The bench has no Wiki, so the script does what Wiki 3 does: the role as the sync of its DocTypes makes it, and the grant
of its patch (`add_roles` for every enabled user). Nothing is committed.
"""

import sys
from unittest.mock import patch

import frappe

from frappe_guard.wiki_role import ROLE, keep_off_desk

CUSTOMER, STAFF = "wiki-role-customer@example.com", "wiki-role-staff@example.com"


def user_type(name):
	return frappe.db.get_value("User", name, "user_type")


def users():
	for email, roles in ((CUSTOMER, []), (STAFF, ["System Manager"])):
		doc = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Wiki", "send_welcome_email": 0}
		)
		doc.insert()
		doc.add_roles(*roles)


def grant():
	for name in (CUSTOMER, STAFF, "Guest"):
		frappe.get_doc("User", name).add_roles(ROLE)


def main(site):
	frappe.init(site)
	frappe.connect()
	keep_off_desk()
	assert not frappe.db.exists("Role", ROLE), "a site without Wiki 3 is left alone"
	users()
	with patch("frappe_guard.wiki_role.wiki_3", new=lambda: True):
		# a migration without the hook: the customer and Guest get the Desk; the hook mends the holders of the role and Guest
		frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert()
		grant()
		assert (user_type(CUSTOMER), user_type("Guest")) == ("System User", "System User")
		keep_off_desk()
		keep_off_desk()
		types = [user_type(name) for name in (CUSTOMER, "Guest", STAFF)]
		assert types == ["Website User", "Website User", "System User"], types
		frappe.db.rollback()

		# a migration with the hook: it runs first, and the role is not there yet
		users()

		keep_off_desk()
		grant()
		types = [user_type(name) for name in (CUSTOMER, "Guest", STAFF)]
		assert types == ["Website User", "Website User", "System User"], types
	frappe.db.rollback()
	print(f"wiki role ok: frappe {frappe.__version__}")


if __name__ == "__main__":
	main(sys.argv[1])

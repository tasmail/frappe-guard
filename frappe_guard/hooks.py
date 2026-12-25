app_name = "frappe_guard"
app_title = "Frappe Guard"
app_publisher = "Andrii Tkachenko"
app_description = (
	"CAPTCHA and rate limit for the public forms and the sign-up/login endpoints of Frappe sites"
)
app_email = "foss@foss.ua"
app_license = "AGPL-3.0-or-later"

after_install = ["frappe_guard.install.after_install"]
# Before the patches of a migration: the role of Wiki 3 gives no desk access (see `frappe_guard/wiki_role.py`).
before_migrate = ["frappe_guard.wiki_role.keep_off_desk"]
auth_hooks = ["frappe_guard.hook.guard_request"]
required_apps = ["frappe"]

# the site key and the two scripts are added to the stock /login page only (see `frappe_guard/website.py`)
update_website_context = ["frappe_guard.website.update_website_context"]

app_name = "frappe_guard"
app_title = "Frappe Guard"
app_publisher = "FOSS-On-Line"
app_description = (
	"CAPTCHA and rate limit for the public forms and the sign-up/login endpoints of Frappe sites"
)
app_email = "foss@foss.ua"
app_license = "mit"

after_install = ["frappe_guard.install.after_install"]
auth_hooks = ["frappe_guard.hook.guard_request"]
required_apps = ["frappe"]

# the scripts act on the stock /login page only (the site key is put in that page, see `frappe_guard/website.py`)
web_include_js = ["/assets/frappe_guard/js/guard.js", "/assets/frappe_guard/js/login.js"]
update_website_context = ["frappe_guard.website.update_website_context"]

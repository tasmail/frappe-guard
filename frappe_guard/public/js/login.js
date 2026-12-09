/*
 * frappe_guard: the token for the forms of the stock /login page (sign-up, password reset, e-mail login link).
 *
 * The stock page posts them through `frappe.call` (`login.call`) without a token. This file wraps `frappe.call` and, for the three
 * commands below only, awaits a token of `guard.js` and sends it in the header `X-Guard-Token`. Every other call, and the password
 * login, go through untouched. It acts only when `window.FRAPPE_GUARD.siteKey` is set: the app puts it in the head of the
 * `/login` page and of no other page (`frappe_guard/website.py`), so on every other page this file does nothing.
 * It loads after the web bundle (`web_include_js`), before the inline script of the page, which looks `frappe.call` up on submit.
 * No failure to get a token is thrown: the call goes without the header and the server decides.
 */
(function (root, factory) {
	"use strict";
	var api = factory();
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	if (typeof window !== "undefined" && root === window) {
		api.install(root);
	}
})(typeof window !== "undefined" ? window : globalThis, function () {
	"use strict";

	var ACTIONS = {
		"frappe.core.doctype.user.user.sign_up": "sign_up",
		"frappe.core.doctype.user.user.reset_password": "reset_password",
		"frappe.www.login.send_login_link": "send_login_link",
	};

	function actionOf(opts) {
		var cmd = opts && typeof opts === "object" ? (opts.args && opts.args.cmd) || opts.method : "";
		return typeof cmd === "string" && Object.prototype.hasOwnProperty.call(ACTIONS, cmd) ? ACTIONS[cmd] : "";
	}

	function install(win) {
		var settings = win.FRAPPE_GUARD;
		if (!settings || !settings.siteKey || !win.FrappeGuard || !win.frappe || !win.frappe.call) {
			return false;
		}
		var original = win.frappe.call;
		if (original.guarded) {
			return false;
		}
		var wrapped = function (opts) {
			var action = actionOf(opts);
			if (!action) {
				return original.apply(this, arguments);
			}
			var self = this;
			return win.FrappeGuard.token(action).then(function (token) {
				var sent = opts;
				if (token) {
					sent = Object.assign({}, opts, {
						headers: Object.assign({}, opts.headers, { "X-Guard-Token": token }),
					});
				}
				return original.call(self, sent);
			});
		};
		wrapped.guarded = true;
		win.frappe.call = wrapped;
		return true;
	}

	return { install: install, ACTIONS: ACTIONS };
});

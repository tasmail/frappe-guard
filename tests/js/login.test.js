"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { install, ACTIONS } = require("../../frappe_guard/public/js/login.js");

const SIGN_UP = "frappe.core.doctype.user.user.sign_up";
const RESET = "frappe.core.doctype.user.user.reset_password";
const LINK = "frappe.www.login.send_login_link";

// A fake page: `frappe.call` records what reaches it, the guard makes a token per action.
function page(options) {
	options = options || {};
	const sent = [];
	const tokens = [];
	const win = {
		frappe: {
			call: function (opts) {
				sent.push({ self: this, opts });
				return Promise.resolve("answer");
			},
		},
		FrappeGuard: {
			token: (action) => {
				tokens.push(action);
				return Promise.resolve(options.token === undefined ? "token-for-" + action : options.token);
			},
		},
	};
	if (!options.noKey) {
		win.FRAPPE_GUARD = { siteKey: "K" };
	}
	return { win, sent, tokens };
}

test("the three commands of the stock page carry a token of their own action in the field guard_token", async () => {
	const p = page();
	assert.equal(install(p.win), true);
	for (const [cmd, action] of [[SIGN_UP, "sign_up"], [RESET, "reset_password"], [LINK, "send_login_link"]]) {
		const answer = await p.win.frappe.call({ type: "POST", url: "/", args: { cmd, email: "a@b.c" }, freeze: true });
		assert.equal(answer, "answer");
		const opts = p.sent[p.sent.length - 1].opts;
		assert.equal(opts.args.guard_token, "token-for-" + action);
		assert.equal(opts.args.cmd, cmd);
		assert.equal(opts.args.email, "a@b.c"); // the rest of the options is kept
		assert.equal(opts.freeze, true);
	}
	assert.deepEqual(p.tokens, ["sign_up", "reset_password", "send_login_link"]);
});

test("the options of the caller are not changed and its headers are kept", async () => {
	const p = page();
	install(p.win);
	const opts = { args: { cmd: SIGN_UP }, headers: { "X-Custom": "1" } };
	await p.win.frappe.call(opts);
	assert.deepEqual(p.sent[0].opts.args, { cmd: SIGN_UP, guard_token: "token-for-sign_up" });
	assert.deepEqual(p.sent[0].opts.headers, { "X-Custom": "1" });
	assert.deepEqual(opts, { args: { cmd: SIGN_UP }, headers: { "X-Custom": "1" } });
});

test("a call by method name without args gets the field too", async () => {
	const p = page();
	install(p.win);
	await p.win.frappe.call({ method: RESET });
	assert.deepEqual(p.sent[0].opts.args, { guard_token: "token-for-reset_password" });
});

test("the password login and every other call go through untouched, without a token being made", async () => {
	const p = page();
	install(p.win);
	const login = { args: { cmd: "login", usr: "u", pwd: "p" } };
	await p.win.frappe.call(login);
	await p.win.frappe.call({ args: { cmd: "frappe.ping" } });
	await p.win.frappe.call({ method: "frappe.client.get_list" });
	await p.win.frappe.call({ args: { cmd: "constructor" } }); // not an own key of the map
	await p.win.frappe.call("some.method", {});
	await p.win.frappe.call({});
	assert.equal(p.tokens.length, 0);
	assert.equal(p.sent[0].opts, login); // the very same object
	assert.equal(p.sent.length, 6);
});

test("a call by method name is covered too", async () => {
	const p = page();
	install(p.win);
	await p.win.frappe.call({ method: LINK });
	assert.equal(p.sent[0].opts.args.guard_token, "token-for-send_login_link");
});

test("without a token the call goes out unchanged and the server decides", async () => {
	const p = page({ token: "" });
	install(p.win);
	const opts = { args: { cmd: RESET } };
	await p.win.frappe.call(opts);
	assert.equal(p.sent[0].opts, opts);
	assert.equal("guard_token" in opts.args, false);
});

test("`this` of the call is kept and the result is a promise that rejects like the original", async () => {
	const p = page();
	const holder = {};
	p.win.frappe.call = function () {
		return Promise.reject(new Error("417"));
	};
	install(p.win);
	holder.call = p.win.frappe.call;
	await assert.rejects(holder.call({ args: { cmd: SIGN_UP } }), /417/);
});

test("nothing is wrapped without a site key, without the guard or without frappe.call, and never twice", () => {
	const noKey = page({ noKey: true });
	const original = noKey.win.frappe.call;
	assert.equal(install(noKey.win), false);
	assert.equal(noKey.win.frappe.call, original);
	assert.equal(install({ FRAPPE_GUARD: { siteKey: "" }, frappe: { call() {} }, FrappeGuard: {} }), false);
	assert.equal(install({ FRAPPE_GUARD: { siteKey: "K" }, frappe: { call() {} } }), false);
	assert.equal(install({ FRAPPE_GUARD: { siteKey: "K" }, FrappeGuard: {} }), false);
	assert.equal(install({ FRAPPE_GUARD: { siteKey: "K" }, FrappeGuard: {}, frappe: {} }), false);
	const p = page();
	assert.equal(install(p.win), true);
	const wrapped = p.win.frappe.call;
	assert.equal(install(p.win), false);
	assert.equal(p.win.frappe.call, wrapped);
});

test("the file as a browser loads it wraps frappe.call once the key and the guard are there", () => {
	const vm = require("node:vm");
	const fs = require("node:fs");
	const source = fs.readFileSync(require.resolve("../../frappe_guard/public/js/login.js"), "utf8");
	const p = page();
	const sandbox = Object.assign(p.win, { Object, Promise });
	sandbox.window = sandbox;
	const original = sandbox.frappe.call;
	vm.runInNewContext(source, sandbox);
	assert.notEqual(sandbox.frappe.call, original);
	const bare = { window: undefined };
	vm.runInNewContext(source, Object.assign(bare, { Object })); // a page without window.frappe: nothing happens
});

test("the commands are the three that the guard maps and the password login is not one", () => {
	assert.deepEqual(Object.keys(ACTIONS).sort(), [LINK, RESET, SIGN_UP].sort());
	assert.equal("login" in ACTIONS, false);
});

test("both files together: a sign-up call loads the provider, makes a token for sign_up and sends it", async () => {
	const vm = require("node:vm");
	const fs = require("node:fs");
	const read = (name) => fs.readFileSync(require.resolve("../../frappe_guard/public/js/" + name), "utf8");
	const sent = [];
	const sandbox = { Object, Promise, Date, setTimeout, clearTimeout, FRAPPE_GUARD: { siteKey: "K" } };
	sandbox.window = sandbox;
	sandbox.document = {
		head: {
			appendChild: (script) => {
				sandbox.grecaptcha = { ready: (cb) => cb(), execute: (key, opts) => Promise.resolve(key + ":" + opts.action) };
				setImmediate(script.onload);
			},
		},
		createElement: () => ({}),
		addEventListener() {},
	};
	sandbox.frappe = { call: (opts) => Promise.resolve(sent.push(opts)) };
	vm.runInNewContext(read("guard.js"), sandbox); // the order of web_include_js
	vm.runInNewContext(read("login.js"), sandbox);
	await sandbox.frappe.call({ type: "POST", url: "/", args: { cmd: SIGN_UP } });
	assert.equal(sent[0].args.guard_token, "K:sign_up");
});

// The `frappe.call` of the stock /login page is the one of `frappe/website/js/website.js`, not the one of the desk: it builds the
// headers itself and ignores `opts.headers`. The real function (Frappe v15.130.1) runs here, under the wrapper.
function websitePage() {
	const vm = require("node:vm");
	const fs = require("node:fs");
	const path = require("node:path");
	const ajax = [];
	const sandbox = {
		Object,
		Promise,
		JSON,
		FRAPPE_GUARD: { siteKey: "K" },
		$: {
			ajax: (settings) => {
				ajax.push(settings);
				const done = { always: () => done };
				return done;
			},
			each: (object, fn) => Object.keys(object).forEach((key) => fn(key, object[key])),
		},
	};
	sandbox.window = sandbox;
	vm.runInNewContext(fs.readFileSync(path.join(__dirname, "fixtures", "website_call.js"), "utf8"), sandbox);
	sandbox.FrappeGuard = { token: async (action) => "TOKEN-" + action };
	return { sandbox, ajax };
}

test("on the real website frappe.call the token reaches $.ajax in the data, because its headers are fixed", async () => {
	const w = websitePage();
	assert.equal(install(w.sandbox), true);
	const args = { cmd: SIGN_UP, email: "a@b.c", full_name: "A" };
	await w.sandbox.frappe.call({ type: "POST", url: "/", args, freeze: true, statusCode: {} });
	const settings = w.ajax[0];
	assert.equal(settings.data.guard_token, "TOKEN-sign_up");
	assert.equal(settings.data.email, "a@b.c");
	assert.equal(settings.data.cmd, SIGN_UP);
	assert.deepEqual(Object.keys(settings.headers).sort(), ["X-Frappe-CMD", "X-Frappe-CSRF-Token"]); // a header would be lost here
	assert.equal("guard_token" in args, false); // the object of the caller is not changed
	await w.sandbox.frappe.call({ type: "POST", url: "/", args: { cmd: "login", usr: "u" }, statusCode: {} });
	assert.equal("guard_token" in w.ajax[1].data, false); // the password login is untouched
});

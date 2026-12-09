"""A stub of `frappe` for the unit tests: they run without a bench, a site or Redis.

The stub module is made once, so the modules of the app that import `frappe` keep working; the autouse fixture resets its state
for every test.
"""

import logging
import sys
import types

import pytest


class _Logger:
	"""Like the logger of a production site: its level is ERROR, and a line below the level is dropped."""

	def __init__(self):
		self.lines = []
		self.levels = []  # the level of every line that was written, in step with `lines`
		self.level = logging.ERROR

	def setLevel(self, level):
		self.level = level

	def _write(self, name, level, message, args):
		if level >= self.level:
			self.levels.append(name)
			self.lines.append(message % args if args else message)

	def info(self, message, *args):
		self._write("info", logging.INFO, message, args)

	def warning(self, message, *args):
		self._write("warning", logging.WARNING, message, args)

	def error(self, message, *args, **kwargs):
		self._write("error", logging.ERROR, message, args)


class FakeCache:
	"""The part of `frappe.cache` (a `redis.Redis` subclass) that the guard uses: a transaction pipeline of SET NX EX and INCR."""

	def __init__(self):
		self.values, self.ttls, self.down = {}, {}, False
		self.round_trips = 0  # one per executed pipeline

	def make_key(self, key):
		return f"db|{key}".encode()

	def pipeline(self, transaction=True):
		return _Pipeline(self)


class _Pipeline:
	def __init__(self, cache):
		self.cache, self.commands = cache, []

	def set(self, key, value, ex=None, nx=False):
		self.commands.append(("set", key, value, ex, nx))

	def incr(self, key):
		self.commands.append(("incr", key))

	def decr(self, key):
		self.commands.append(("decr", key))

	def execute(self):
		if self.cache.down:
			raise ConnectionError("redis is down")
		if self.commands:  # real redis-py does no I/O for an empty pipeline
			self.cache.round_trips += 1
		results = []
		for command in self.commands:
			if command[0] == "set":
				_, key, value, ex, nx = command
				if nx and key in self.cache.values:
					results.append(None)
				else:
					self.cache.values[key], self.cache.ttls[key] = value, ex
					results.append(True)
			else:
				self.cache.values[command[1]] += 1 if command[0] == "incr" else -1
				results.append(self.cache.values[command[1]])
		return results


class _Db:
	def __init__(self):
		self.singles = {}

	def get_single_value(self, doctype, field):
		return self.singles.get((doctype, field))


def _frappe_url_map():
	"""The routing of `frappe/api/__init__.py` (v15) with the same mounts and options and stand-in endpoints."""
	from werkzeug.routing import Map, Rule, Submount

	def v1_rpc(**kw):
		return "rpc"

	def v2_rpc(**kw):
		return "rpc"

	def v2_upload(**kw):
		return "upload"

	def other(**kw):
		return "other"

	v1 = [
		Rule("/method/<path:method>", endpoint=v1_rpc),
		Rule("/resource/<doctype>", methods=["GET"], endpoint=other),
		Rule("/resource/<doctype>/<path:name>/", methods=["GET"], endpoint=other),
	]
	v2 = [
		Rule("/method/login", endpoint=other),
		Rule("/method/logout", endpoint=other),
		Rule("/method/ping", endpoint=other),
		Rule("/method/upload_file", endpoint=v2_upload),
		Rule("/method/<method>", endpoint=v2_rpc),
		Rule("/method/<doctype>/<method>", endpoint=v2_rpc),
		Rule("/document/<doctype>", methods=["GET"], endpoint=other),
	]
	url_map = Map(
		[Submount("/api", v1), Submount("/api/v1", v1), Submount("/api/v2", v2)],
		strict_slashes=False,
		merge_slashes=False,
	)
	return (
		url_map,
		types.SimpleNamespace(handle_rpc_call=v1_rpc),
		types.SimpleNamespace(handle_rpc_call=v2_rpc, upload_file=v2_upload),
	)


def _make_frappe():
	frappe = types.ModuleType("frappe")
	frappe.ValidationError = type("ValidationError", (Exception,), {})
	frappe._ = lambda text: text

	def throw(message, exc=frappe.ValidationError):
		raise exc(message)

	frappe.throw = throw
	frappe.get_installed_apps = lambda: ["frappe", "frappe_guard"]
	frappe.log = _Logger()
	frappe.logger = lambda name=None: frappe.log

	def get_attr(name):  # the guard must not use it: it throws and leaves a message in the response
		raise AssertionError("frappe.get_attr is not for the hook")

	frappe.get_attr = get_attr
	handler = types.ModuleType("frappe.handler")
	frappe.handler = handler
	frappe.get_request_header = lambda name, default=None: frappe.headers.get(name, default)
	model = types.ModuleType("frappe.model")
	document = types.ModuleType("frappe.model.document")
	document.Document = type("Document", (), {})
	api = types.ModuleType("frappe.api")
	api.API_URL_MAP, api.v1, api.v2 = _frappe_url_map()
	handler.upload_file = api.v2.upload_file  # `frappe/api/v2.py` imports it from `frappe.handler`
	modules = types.ModuleType("frappe.modules")
	modules_utils = types.ModuleType("frappe.modules.utils")

	def load_doctype_module(doctype):
		if doctype not in frappe.doctype_modules:
			raise ImportError(doctype)
		return types.SimpleNamespace(__name__=frappe.doctype_modules[doctype])

	modules_utils.load_doctype_module = load_doctype_module
	sys.modules.update(
		{
			"frappe": frappe,
			"frappe.handler": handler,
			"frappe.model": model,
			"frappe.model.document": document,
			"frappe.api": api,
			"frappe.api.v1": api.v1,
			"frappe.api.v2": api.v2,
			"frappe.modules": modules,
			"frappe.modules.utils": modules_utils,
		}
	)
	return frappe


FRAPPE = _make_frappe()


def _reset_provider(module):
	module.BREAKER.count, module.BREAKER.open_until = 0, 0.0
	module.IN_FLIGHT = __import__("threading").BoundedSemaphore(module.MAX_IN_FLIGHT)


@pytest.fixture(autouse=True)
def frappe_stub():
	FRAPPE.local = types.SimpleNamespace(conf={}, form_dict={}, request=None, site="test.local")
	FRAPPE.conf = FRAPPE.local.conf
	FRAPPE.flags = types.SimpleNamespace(in_test=False)
	FRAPPE.db = _Db()
	FRAPPE.cache = FakeCache()
	FRAPPE.form_dict = {}
	FRAPPE.headers = {}
	FRAPPE.session = types.SimpleNamespace(user="Guest")
	FRAPPE.doctype_modules = {}
	FRAPPE.log.lines.clear()
	FRAPPE.log.levels.clear()
	FRAPPE.log.level = logging.ERROR
	for name, reset in (
		("frappe_guard.clientip", lambda m: m._warned.clear()),
		("frappe_guard.config", lambda m: m.reset()),
		("frappe_guard.actions", lambda m: m._RESOLVED.clear()),
		("frappe_guard.providers.recaptcha_v3", _reset_provider),
	):
		if name in sys.modules:
			reset(sys.modules[name])
	return FRAPPE

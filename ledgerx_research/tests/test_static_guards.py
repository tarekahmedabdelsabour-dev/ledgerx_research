"""Static guards (pure python, no frappe needed). They fail on the classes of bug that already bit this project:

* Frappe 16.61 treats a has_permission hook that returns None as a DENY.
* "System User" is a user type, not a role: a Page or DocType permission with it opens for nobody.
* Select options with a literal backslash-n instead of real newlines.
* State-changing whitelisted calls open to GET (a link on another site could trigger them: CSRF).
* hooks.py pointing at a function that does not exist.
* Arabic strings that lost a {0} placeholder.
"""
import ast
import csv
import json
import os
import re

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = ("node_modules", "__pycache__", os.sep + "tests" + os.sep, os.sep + "public" + os.sep + "dist")
MUTATING = re.compile(r"\.(insert|submit|cancel|delete|delete_doc|rename_doc|db_set)\(|frappe\.db\.set_value\(")
# read-only helpers that merely look like they mutate (they compute into an unsaved document)
GET_OK = {"load_data", "load_vehicles", "what_if", "simulate_risk"}


def _walk(ext):
	for d, _dn, fn in os.walk(PKG):
		if any(s in d + os.sep for s in SKIP):
			continue
		for f in fn:
			if f.endswith(ext):
				yield os.path.join(d, f)


def _functions(path):
	src = open(path, encoding="utf-8").read()
	tree = ast.parse(src)
	return src, [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]


def test_json_files_parse():
	for p in _walk(".json"):
		json.load(open(p, encoding="utf-8"))


def test_has_permission_never_returns_none():
	for p in _walk(".py"):
		_src, fns = _functions(p)
		for fn in fns:
			if fn.name != "has_permission":
				continue
			for r in [n for n in ast.walk(fn) if isinstance(n, ast.Return)]:
				bare = r.value is None or (isinstance(r.value, ast.Constant) and r.value.value is None)
				assert not bare, f"{p}:{r.lineno} has_permission returns None (Frappe 16.61 denies on None; return True)"


def test_no_system_user_role():
	for p in _walk(".json"):
		j = json.load(open(p, encoding="utf-8"))
		if not isinstance(j, dict):
			continue
		for row in (j.get("permissions") or []) + (j.get("roles") or []):
			assert row.get("role") != "System User", f"{p}: 'System User' is a user type, use 'Desk User'"


def test_select_options_have_real_newlines():
	for p in _walk(".json"):
		j = json.load(open(p, encoding="utf-8"))
		if isinstance(j, dict) and j.get("doctype") == "DocType":
			for f in j.get("fields", []):
				if f.get("fieldtype") == "Select":
					assert "\\n" not in (f.get("options") or ""), f"{p}: {f.get('fieldname')} has a literal backslash-n"


def test_doctype_fieldnames_unique_and_ordered():
	for p in _walk(".json"):
		j = json.load(open(p, encoding="utf-8"))
		if isinstance(j, dict) and j.get("doctype") == "DocType":
			names = [f["fieldname"] for f in j.get("fields", []) if f.get("fieldname")]
			assert len(names) == len(set(names)), f"{p}: duplicate fieldname"
			for o in j.get("field_order") or []:
				assert o in names, f"{p}: field_order has {o} but no such field"


def test_mutating_whitelists_are_post_only():
	for p in _walk(".py"):
		src, fns = _functions(p)
		for fn in fns:
			decs = [ast.unparse(d) for d in fn.decorator_list if "whitelist" in ast.unparse(d)]
			if not decs or "POST" in decs[0] or fn.name in GET_OK:
				continue
			body = ast.get_source_segment(src, fn) or ""
			assert not MUTATING.search(body), f"{p}:{fn.lineno} {fn.name} changes data but is open to GET: use @frappe.whitelist(methods=[\"POST\"])"


def test_hooks_point_at_real_functions():
	for d in os.listdir(PKG):
		hp = os.path.join(PKG, d, "hooks.py")
		if not os.path.isfile(hp):
			hp = os.path.join(PKG, "hooks.py") if os.path.isfile(os.path.join(PKG, "hooks.py")) else None
		if not hp:
			continue
		base = os.path.dirname(hp)
		pkg = os.path.basename(base)
		for m in re.finditer(r'["\']((?:[A-Za-z_]\w*\.)+[A-Za-z_]\w*)["\']', open(hp, encoding="utf-8").read()):
			parts = m.group(1).split(".")
			if parts[0] != pkg or len(parts) < 3:
				continue
			mod = os.path.join(os.path.dirname(base), *parts[:-1]) + ".py"
			if not os.path.isfile(mod):
				continue
			src = open(mod, encoding="utf-8").read()
			if "globals()" in src or "setattr(" in src:
				continue
			names = {n.name for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
			names |= {t.id for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
			assert parts[-1] in names, f"hooks.py names {m.group(1)} but {parts[-1]} is not defined in {mod}"
		break


def test_arabic_csv_keeps_placeholders_and_has_no_duplicates():
	for p in _walk(".csv"):
		if not p.endswith("ar.csv"):
			continue
		seen = set()
		for row in csv.reader(open(p, encoding="utf-8", newline="")):
			if len(row) < 2:
				continue
			assert row[0] not in seen, f"{p}: duplicate key {row[0][:40]!r}"
			seen.add(row[0])
			assert sorted(re.findall(r"\{\d*\}", row[0])) == sorted(re.findall(r"\{\d*\}", row[1])), f"{p}: placeholder mismatch in {row[0][:40]!r}"

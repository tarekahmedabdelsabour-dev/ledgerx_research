"""Frappe v16 finds a DocType's controller with getattr(module, doctype.replace(" ", "").replace("-", ""))
and raises ImportError(<doctype>) when the class is not named exactly that, so "LedgerX Scan Session" needs
`class LedgerXScanSession`, not `LedgerxScanSession`. Nothing else in the suite would notice."""
import glob
import json
import os
import re

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_every_controller_class_is_named_exactly_as_frappe_looks_it_up():
	checked = 0
	wrong = []
	for jf in glob.glob(os.path.join(PKG, "**", "doctype", "*", "*.json"), recursive=True):
		with open(jf, encoding="utf-8") as fh:
			d = json.load(fh)
		py = jf[:-5] + ".py"
		if d.get("doctype") != "DocType" or not os.path.exists(py):
			continue
		want = d["name"].replace(" ", "").replace("-", "")
		with open(py, encoding="utf-8") as fh:
			classes = re.findall(r"^class (\w+)\(", fh.read(), re.M)
		checked += 1
		if want not in classes:
			wrong.append(f"{d['name']}: needs class {want}, file has {classes}")
	assert checked, "no doctypes found: the glob is wrong"
	assert not wrong, wrong

"""Demo data for Operations Research: ten analyses and plans, each solved through the app's own Solve method (the numpy / scipy engines),
so every document opens with a verified result, a summary and the tables filled in.

    bench --site mysite.localhost execute ledgerx_research.demo.run

This app is about operations research (break-even, investment, lease or buy, make or buy, pricing, product mix, schedule, routes, supplier
allocation), so the demo creates plans and analyses on the foundation items: there are no research projects or lab samples in it.
Run ledgerx.demo.foundation first (company LedgerX Egypt, items LX-*, customers, suppliers). Run ledgerx_manufacturing.demo.run before this
one to get a schedule plan built from real work orders (without them that step is skipped with a note).
Idempotent: each document is found by a distinctive field value and only solved while it is still a Draft. Each step commits on its own;
failures (including a plan that does not solve) are logged in Error Log under titles starting 'Demo research'. OR Settings is filled only where empty.
Steps that need scipy (product mix, schedule, routes, supplier allocation) print a note and are skipped when numpy or scipy is missing.
"""
import frappe
from frappe.utils import add_days, now_datetime

from ledgerx.shared import run_each

COMPANY = "LedgerX Egypt"
OK = ("Solved", "Needs Attention")


def _say(msg):
	print(msg)


def _items(*codes):
	missing = [c for c in codes if not frappe.db.exists("Item", c)]
	if missing:
		frappe.throw(f"Items missing: {', '.join(missing)}. Run ledgerx.demo.foundation first.")


def _plan(doctype, marker, values):
	"""Create the document unless one with the marker values exists, then Solve it while it is a Draft."""
	name = frappe.db.get_value(doctype, marker, "name")
	doc = frappe.get_doc(doctype, name) if name else frappe.get_doc({"doctype": doctype, **marker, **values}).insert(ignore_permissions=True)
	if doc.status == "Draft":
		doc.solve()
		doc.reload()
		if doc.status not in OK:
			frappe.throw(f"{doctype} {doc.name} did not solve (status {doc.status}): {doc.summary_html}")
	return doc


def _settings(_x):
	s = frappe.get_doc("OR Settings")
	changed = False
	for field, value in (("company", COMPANY), ("holding_rate_pct", 20), ("default_order_cost", 150), ("default_lead_days", 7), ("service_level_pct", 95)):
		if not s.get(field):
			s.set(field, value)
			changed = True
	if changed:
		s.flags.ignore_mandatory = True
		s.save(ignore_permissions=True)


def _breakeven(_x):
	_items("LX-DESK", "LX-CHAIR", "LX-PRINTER")
	_plan("Break Even Analysis", {"company": COMPANY, "from_date": "2026-01-01", "to_date": "2026-12-31"}, {"target_profit": 100000, "capacity_units": 1500, "risk_sd_pct": 10,
		"products": [{"item_code": "LX-DESK", "price": 3200, "variable_cost": 2100, "qty": 300}, {"item_code": "LX-CHAIR", "price": 1800, "variable_cost": 1150, "qty": 500},
			{"item_code": "LX-PRINTER", "price": 6500, "variable_cost": 4900, "qty": 80}],
		"fixed_costs": [{"cost_name": "Showroom rent", "amount": 90000, "is_cash": 1}, {"cost_name": "Salaries", "amount": 210000, "is_cash": 1}, {"cost_name": "Equipment depreciation", "amount": 25000, "is_cash": 0}]})


def _investment(row):
	name, rate, risk, flows = row
	_plan("Investment Analysis", {"project_name": name}, {"company": COMPANY, "discount_rate_pct": rate, "risk_sd_pct": risk,
		"cash_flows": [{"year": y, "amount": a} for y, a in enumerate(flows)]})


def _lease(_x):
	_plan("Lease or Buy Analysis", {"asset": "Demo: delivery van"}, {"price": 850000, "residual": 250000, "life_years": 8, "rate_pct": 10, "yearly_cost_own": 40000,
		"lease_payment": 165000, "lease_years": 5, "lease_cost_extra": 12000})


def _make_or_buy(_x):
	_items("LX-DESK")
	_plan("Make or Buy Analysis", {"company": COMPANY, "item_code": "LX-DESK", "annual_volume": 1200}, {"make_fixed": 180000, "make_variable": 1850, "buy_fixed": 20000, "buy_price": 2300})


def _pricing(_x):
	_items("LX-CHAIR")
	_plan("Pricing Analysis", {"company": COMPANY, "item_code": "LX-CHAIR", "current_price": 1800}, {"elasticity": 1.8, "cost": 1150, "current_qty": 120, "model": "Constant elasticity",
		"min_price": 1500, "max_price": 2400, "capacity": 220, "discount_pct": 10})


def _mix(_x):
	import json

	_items("LX-DESK", "LX-CHAIR", "LX-PRINTER")
	prods = [("LX-DESK", 3200, 2100, {"Steel (kg)": 8, "Assembly hours": 3}, 40, 0), ("LX-CHAIR", 1800, 1150, {"Steel (kg)": 2.5, "Assembly hours": 1.2, "Fabric (m)": 1.5}, 0, 150),
		("LX-PRINTER", 6500, 4900, {"Steel (kg)": 1, "Assembly hours": 0.8}, 0, 60)]
	_plan("Product Mix Plan", {"company": COMPANY, "planning_days": 45, "whole_units": 1}, {"cap_by_orders": 0, "risk_draws": 300,
		"products": [{"item_code": c, "price": p, "unit_cost": k, "margin": p - k, "usage_json": json.dumps(u), "min_qty": lo, "max_qty": hi} for c, p, k, u, lo, hi in prods],
		"resources": [{"resource": "Steel (kg)", "kind": "Material", "available": 600}, {"resource": "Assembly hours", "kind": "Workstation Hours", "available": 220},
			{"resource": "Fabric (m)", "kind": "Material", "available": 90}]})


def _schedule(_x):
	ops = []
	for i, wo in enumerate(frappe.get_all("Work Order", filters={"docstatus": 1, "company": COMPANY}, pluck="name", order_by="creation asc", limit=4)):
		for r in frappe.get_all("Work Order Operation", filters={"parent": wo}, fields=["operation", "workstation", "time_in_mins", "sequence_id"], order_by="idx asc"):
			if r.workstation:
				ops.append({"work_order": wo, "operation": r.operation, "workstation": r.workstation, "sequence": r.sequence_id or 1, "hours": max(round((r.time_in_mins or 0) / 60, 2), 0.5),
					"due_date": add_days(now_datetime(), 2 + i)})
	if not ops:
		_say("    schedule: no work orders found (run ledgerx_manufacturing.demo.run first), skipped")
		return
	_plan("Schedule Plan", {"company": COMPANY, "start_at": "2026-12-01 08:00:00"}, {"hours_per_day": 8, "operations": ops})


def _routes(_x):
	stops = [("Delta Trading", 30.0626, 31.2497, 120), ("Nile Retail", 30.0131, 31.2089, 90), ("Gulf Supplies", 30.0771, 31.3459, 140), ("Pearl Hospitality", 29.9870, 31.2118, 60),
		("Horizon Clinics", 30.1283, 31.3086, 110), ("Sunrise Schools", 30.0459, 31.4913, 150), ("Atlas Motors", 29.9602, 31.2569, 80)]
	_plan("Route Plan", {"company": COMPANY, "depot_name": "Demo depot Cairo"}, {"depot_lat": 30.0444, "depot_lng": 31.2357, "load_basis": "Quantity", "vehicle_capacity": 400, "max_vehicles": 3,
		"vehicles": [{"vehicle": "Van 1", "driver": "Ahmed Hassan", "capacity": 400, "cost_per_km": 6.5}, {"vehicle": "Van 2", "driver": "Mohamed Ali", "capacity": 300, "cost_per_km": 5}],
		"stops": [{"stop": n, "customer": n if frappe.db.exists("Customer", n) else None, "lat": la, "lng": lo, "demand": d} for n, la, lo, d in stops]})


def _allocation(_x):
	_items("LX-PAPER", "LX-INK", "LX-CHAIR")
	suppliers = ["Prime Distribution", "Orient Imports", "Metro Wholesale", "Sahara Logistics"]
	for s in suppliers:
		if not frappe.db.exists("Supplier", s):
			frappe.throw(f"Supplier {s} is missing. Run ledgerx.demo.foundation first.")
	offers = [(0, "LX-PAPER", 235, 600, 100, 5, 96), (1, "LX-PAPER", 225, 500, 200, 9, 92), (2, "LX-PAPER", 248, 900, 0, 3, 98), (0, "LX-INK", 395, 250, 50, 5, 95),
		(3, "LX-INK", 380, 200, 100, 12, 91), (1, "LX-INK", 410, 400, 0, 6, 97), (2, "LX-CHAIR", 1650, 100, 20, 8, 94), (3, "LX-CHAIR", 1580, 120, 40, 11, 90), (1, "LX-CHAIR", 1700, 200, 0, 5, 97)]
	_plan("Supplier Allocation Plan", {"company": COMPANY, "max_share_pct": 65, "max_lead_days": 14}, {"min_quality_pct": 90, "budget": 600000, "supplier_setup_cost": 2500,
		"needs": [{"item_code": "LX-PAPER", "qty": 800}, {"item_code": "LX-INK", "qty": 300}, {"item_code": "LX-CHAIR", "qty": 150}],
		"offers": [{"supplier": suppliers[s], "item_code": i, "price": p, "capacity": c, "moq": m, "lead_days": d, "quality": q} for s, i, p, c, m, d, q in offers]})


def _have_scipy():
	try:
		import numpy  # noqa: F401
		import scipy  # noqa: F401
		from scipy.optimize import linprog, milp  # noqa: F401
		return True
	except ImportError:
		return False


def run():
	_say("Operations research demo data")
	scipy_ok = _have_scipy()
	if not scipy_ok:
		_say("  Note: numpy / scipy not installed (pip install scipy in the bench environment): the optimisation steps are skipped.")
	invest = [("Demo: Alexandria packaging line", 12, 15, [-1500000, 420000, 450000, 470000, 480000, 500000]),
		("Demo: Giza showroom refit", 14, 20, [-800000, 150000, 150000, 150000, 150000, 150000])]
	steps = [("Settings", _settings, [1], False), ("Break-even analysis", _breakeven, [1], False), ("Investment analyses", _investment, invest, False), ("Lease or buy", _lease, [1], False),
		("Make or buy", _make_or_buy, [1], False), ("Pricing", _pricing, [1], False), ("Product mix (scipy)", _mix, [1], True), ("Schedule (scipy)", _schedule, [1], True),
		("Delivery routes (scipy)", _routes, [1], True), ("Supplier allocation (scipy)", _allocation, [1], True)]
	failed_any = False
	for label, fn, items, needs_scipy in steps:
		if needs_scipy and not scipy_ok:
			_say(f"  {label}: skipped (scipy missing)")
			continue
		done, failed = run_each(items, fn, f"Demo research: {label}")
		failed_any = failed_any or bool(failed)
		_say(f"  {label}: {len(done)} ok, {len(failed)} failed")
	_say("Some steps failed. Open Error Log (titles start with 'Demo research') and send me the errors." if failed_any else "Done. Open the Operations Research workspace.")

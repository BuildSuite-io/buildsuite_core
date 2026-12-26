# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""What happened on a site, day by day, and where the work stands (prototype S535, S536).

The rules behind the project dashboard, on plain rows: no database reads and no permission checks
here (api/site_dashboard reads the records and checks who may see them). Nothing is typed for the
dashboard; every figure comes from a record the site or the office already files.

Rows are frappe._dict. Dates are datetime.date.

People are counted once a day: the company's own workers from the attendance registers (each worker
once, whatever number of rows) plus the subcontractors' heads from the manpower entries. The skilled
and unskilled count typed on a progress entry stands in only on a day when neither was filed; the
three are never added together.
"""

import frappe
from frappe.utils import cint, date_diff, flt

# A started task with no progress update for this many days is listed as needing attention.
QUIET_DAYS = 14
DIARY_KINDS = ("progress", "photos", "labour", "purchases", "used", "delays")


def entries_by_task(tasks, entries) -> dict:
	"""Task name -> its progress entries, oldest first."""
	out = {t.name: [] for t in tasks}
	for e in entries:
		if e.task in out and e.entry_date:
			out[e.task].append(e)
	for rows in out.values():
		rows.sort(key=lambda e: (e.entry_date, str(e.creation or ""), e.name))
	return out


def progress_at(task, entries, day) -> float:
	"""A task's progress at the end of a day: its last update by then. A task closed without a
	progress entry (marked complete) has no history, so it counts from its planned finish."""
	if not entries:
		return flt(task.progress) if flt(task.progress) and task.end_date and task.end_date <= day else 0.0
	pct = 0.0
	for e in entries:
		if e.entry_date > day:
			break
		pct = flt(e.cumulative_progress)
	return pct


def progress_history(tasks, by_task, start, as_of) -> list[dict]:
	"""The project's progress on every day it moved, and on `as_of`: [{date, pct}]. The mean of its
	tasks, which is what the project's own percentage is (utils/task.compute_project_progress)."""
	if not tasks:
		return []
	days = {as_of}
	if start and start < as_of:
		days.add(start)
	for t in tasks:
		rows = by_task[t.name]
		if not rows and flt(t.progress) and t.end_date and t.end_date <= as_of:
			days.add(t.end_date)
		days.update(e.entry_date for e in rows if e.entry_date <= as_of)
	return [
		{
			"date": day,
			"pct": round(sum(progress_at(t, by_task[t.name], day) for t in tasks) / len(tasks), 1),
		}
		for day in sorted(days)
	]


def attention_list(tasks, by_task, as_of) -> list[dict]:
	"""Unfinished work that is blocked, past its planned finish, or has had no update for
	QUIET_DAYS. Blocked first, then the latest."""
	out = []
	for t in tasks:
		if t.task_status == "Completed" or flt(t.progress) >= 100:
			continue
		last = next((e for e in reversed(by_task[t.name]) if e.entry_date <= as_of), None)
		blocked = bool(last and cint(last.blocker)) or t.task_status == "Blocked"
		days_late = date_diff(as_of, t.end_date) if t.end_date and t.end_date < as_of else 0
		quiet = date_diff(as_of, last.entry_date) if last and flt(t.progress) > 0 else 0
		if not days_late and not blocked and quiet < QUIET_DAYS:
			continue
		out.append(
			{
				"task": t.name,
				"subject": t.subject or t.name,
				"progress": flt(t.progress),
				"blocked": blocked,
				"note": (last.blocker_detail or last.narrative or "") if blocked and last else "",
				"days_late": days_late,
				"quiet_days": quiet,
				"last_update": last.entry_date if last else None,
			}
		)
	out.sort(key=lambda a: (not a["blocked"], -a["days_late"], -a["quiet_days"], a["subject"]))
	return out


def _new_day(day):
	return frappe._dict(
		date=day,
		moves=[],
		deliveries=[],
		orders=[],
		used=[],
		machines=[],
		due=[],
		finished=[],
		stages=[],
		labour=None,
		recorded=False,
		gap_before=0,
	)


def build_diary(
	*,
	tasks,
	by_task,
	as_of,
	photos_of=None,
	deliveries=(),
	orders=(),
	used=(),
	machines=(),
	labour_rows=(),
	manpower=(),
	stages=(),
	trade_of=None,
) -> list[dict]:
	"""One record for every day up to `as_of` with anything on it, newest first.

	moves       progress entries, each with the percentage it moved from and to, and its photos
	deliveries  goods received (a return is negative)     orders    purchase orders placed
	used        material issued to the work               machines  machinery usage
	labour      who was there: {own, subcontract, reported, total, ot_hours, trades}
	due         tasks planned to finish that day and not finished, with their progress then
	finished    tasks that reached 100% that day, with the days they were late
	stages      stages planned to start or finish that day
	recorded    False on a day that carries plan dates only
	gap_before  days with no site record between this one and the record before it
	"""
	photos_of, trade_of = photos_of or {}, trade_of or {}
	days = {}

	def day(d):
		if not d or d > as_of:
			return None
		return days.setdefault(d, _new_day(d))

	def record(d):
		found = day(d)
		if found is not None:
			found.recorded = True
		return found

	for t in tasks:
		rows = by_task[t.name]
		before, done = 0.0, False
		for e in rows:
			to = flt(e.cumulative_progress)
			d = record(e.entry_date)
			if d:
				d.moves.append(
					{
						"entry": e.name,
						"task": t.name,
						"subject": t.subject or t.name,
						"project": t.project,
						"from": before,
						"to": to,
						"qty": flt(e.progress_qty) if e.progress_uom else None,
						"uom": e.progress_uom,
						"narrative": e.narrative,
						"weather": e.weather,
						"blocker": bool(cint(e.blocker)),
						"blocker_detail": e.blocker_detail,
						"reported": cint(e.skilled) + cint(e.unskilled),
						"owner": e.owner,
						"photos": photos_of.get(e.name, []),
					}
				)
				if to >= 100 and not done:
					late = date_diff(e.entry_date, t.end_date) if t.end_date else 0
					d.finished.append(
						{"task": t.name, "subject": t.subject or t.name, "days_late": max(0, late)}
					)
			done = done or to >= 100
			before = to
		if t.end_date and t.end_date < as_of:
			pct = progress_at(t, rows, t.end_date)
			if pct < 100:
				day(t.end_date).due.append({"task": t.name, "subject": t.subject or t.name, "pct": pct})

	for rows, key in ((deliveries, "deliveries"), (orders, "orders"), (used, "used"), (machines, "machines")):
		for r in rows:
			d = record(r.date)
			if d:
				d[key].append(r)

	by_name = {t.name: t for t in tasks}
	for s in stages:
		own = [by_name[n] for n in s.tasks if n in by_name]
		if s.planned_start and s.planned_start <= as_of:
			day(s.planned_start).stages.append(
				{"stage": s.name, "stage_name": s.stage_name, "kind": "start", "pct": None}
			)
		if s.planned_end and s.planned_end < as_of:
			pct = (
				round(sum(progress_at(t, by_task[t.name], s.planned_end) for t in own) / len(own))
				if own
				else None
			)
			day(s.planned_end).stages.append(
				{"stage": s.name, "stage_name": s.stage_name, "kind": "end", "pct": pct}
			)

	_add_people(record, days, labour_rows, manpower, trade_of)

	out = sorted(days.values(), key=lambda d: d.date, reverse=True)
	newer = None
	for d in out:
		if not d.recorded:
			continue
		if newer:
			newer.gap_before = max(0, date_diff(newer.date, d.date) - 1)
		newer = d
	return out


def _add_people(record, days, labour_rows, manpower, trade_of):
	own, sub = {}, {}
	for r in labour_rows:
		if not r["date"] or not (r["man_days"] > 0 or r["regular_hours"] > 0 or r["ot_hours"] > 0):
			continue
		x = own.setdefault(r["date"], {"workers": set(), "ot": 0.0})
		x["workers"].add(r["employee"])
		x["ot"] += flt(r["ot_hours"])
	for r in manpower:
		if not r.date:
			continue
		x = sub.setdefault(r.date, {"heads": 0, "ot": 0.0, "trades": {}})
		x["heads"] += cint(r.headcount)
		x["ot"] += flt(r.overtime_hours)
		x["trades"][r.trade] = x["trades"].get(r.trade, 0) + cint(r.headcount)
	for d in set(own) | set(sub):
		record(d)

	for d in days.values():
		o, s = own.get(d.date), sub.get(d.date)
		workers = o["workers"] if o else set()
		heads = s["heads"] if s else 0
		reported = sum(m["reported"] for m in d.moves)
		counted = len(workers) + heads
		if not counted and not reported:
			continue
		trades = dict(s["trades"]) if s else {}
		for w in workers:
			trade = trade_of.get(w) or ""
			trades[trade] = trades.get(trade, 0) + 1
		d.labour = {
			"own": len(workers),
			"subcontract": heads,
			"reported": 0 if counted else reported,
			"total": counted or reported,
			"ot_hours": round((o["ot"] if o else 0) + (s["ot"] if s else 0), 1),
			"trades": [
				{"trade": name, "count": n} for name, n in sorted(trades.items(), key=lambda kv: -kv[1])
			]
			if counted
			else [],
		}


def day_has(d, kind: str) -> bool:
	"""Whether a day has anything of a kind (DIARY_KINDS). A blank kind is anything at all."""
	if kind == "progress":
		return bool(d.moves)
	if kind == "photos":
		return any(m["photos"] for m in d.moves)
	if kind == "labour":
		return bool(d.labour)
	if kind == "purchases":
		return bool(d.deliveries or d.orders)
	if kind == "used":
		return bool(d.used or d.machines)
	if kind == "delays":
		return bool(
			d.due
			or any(m["blocker"] for m in d.moves)
			or any(f["days_late"] for f in d.finished)
			or any(s["kind"] == "end" and s["pct"] is not None and s["pct"] < 100 for s in d.stages)
		)
	return True


def people_by_week(diary, start) -> list[dict]:
	"""The average number of people on the days that were counted, for each week from `start`."""
	weeks = {}
	for d in diary:
		if not d.labour or d.date < start:
			continue
		w = weeks.setdefault(date_diff(d.date, start) // 7, [0, 0])
		w[0] += d.labour["total"]
		w[1] += 1
	return [{"week": k, "people": round(total / n)} for k, (total, n) in sorted(weeks.items())]

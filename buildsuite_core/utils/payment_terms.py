def clear_unused_timing(rows):
	"""A milestone keeps only the timing its Payable uses: a stage, or a day count or date."""
	for row in rows:
		if row.payable != "Stage completes":
			row.stage = row.stage_planning = None
		if row.payable != "On a date":
			row.days_after_project_start = row.due_date = None

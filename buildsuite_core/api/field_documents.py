# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field (/field): a project's documents on the phone (prototype SiteDocumentsFlow and
SiteDocumentViewerView). The same files the full app shows:

	the project's own files         File rows attached to the Project (its Attachments tab)
	Task files, a folder per task   File rows attached to the Task (TaskAttachments) and the
	                                photos on its Task Progress Entries

The project home's Documents tile (api.field._documents) counts the project's and its tasks'
files. Files are read with frappe.get_list, so File's own permission rules apply: someone sees a
private file only if they may read the record it is attached to (or it is theirs).

Adding a file is Frappe's own upload (upload_file, attached to the Project or the Task), which
checks write permission on that record (and the File itself checks it again). `can_upload` on
get_documents (the Project) and get_task_documents (the Task) says whether the person may: write
on the record and create on File, so the screen offers it only then.

Removing one (remove_file) is for whoever added it or may change the record it is attached to,
while that record is not submitted (a project or a task never is): Frappe's own File rule, plus
the submitted check. Each listed file says whether the person may (`can_remove`). The same endpoint
removes a photo on an expense or a progress update the person may still change.

Every list is a page at a time (utils/field_paging): {rows, has_more, total}. The counts on the
folders (get_documents, get_task_documents) count everything, not only a page."""

import frappe
from frappe import _
from frappe.utils import cint

from buildsuite_core.utils.field_paging import get_page, page_args, page_of

FILE_FIELDS = [
	"name",
	"file_name",
	"file_url",
	"file_size",
	"is_private",
	"creation",
	"owner",
	"attached_to_doctype",
	"attached_to_name",
]
IMAGE_EXTS = ("jpg", "jpeg", "png", "gif", "webp", "svg", "bmp", "avif", "heic")
# A photo is an image file; filtering in SQL keeps the photo counts and pages exact.
IMAGE_OR_FILTERS = [["file_url", "like", f"%.{ext}"] for ext in IMAGE_EXTS]


def _is_image(row):
	url = (row.get("file_url") or row.get("file_name") or "").split("?")[0]
	return url.rsplit(".", 1)[-1].lower() in IMAGE_EXTS


def _file_filters(doctype, names):
	return {"attached_to_doctype": doctype, "attached_to_name": ["in", list(names)], "is_folder": 0}


def _people(rows):
	"""Full names of the people who added these files (people by name, never email)."""
	users = list({r.owner for r in rows if r.owner})
	if not users:
		return {}
	return dict(
		frappe.get_all("User", filters={"name": ["in", users]}, fields=["name", "full_name"], as_list=True)
	)


def _shape(rows):
	names = _people(rows)
	may = _removable(rows)
	return [
		{
			"name": r.name,
			"file_name": r.file_name or (r.file_url or "").rsplit("/", 1)[-1],
			"file_url": r.file_url,
			"file_size": cint(r.file_size),
			"is_private": cint(r.is_private),
			"is_image": _is_image(r),
			"creation": str(r.creation),
			"owner": r.owner,
			"owner_name": names.get(r.owner) or r.owner,
			"can_remove": may(r),
		}
		for r in rows
	]


# The records a removable file may be attached to: the project's documents, and the Field records
# whose photos the app shows (an expense's receipts, a progress update's photos).
REMOVABLE_ON = ("Project", "Task", "Task Progress Entry", "Expense Entry")
# Records that are never submitted, whose files may always be corrected.
_NEVER_SUBMITTED = ("Project", "Task")


def _may_upload(record):
	"""What Frappe's upload_file and the File check: write on the record, and create on File."""
	return bool(frappe.has_permission(record.doctype, "write", record)) and bool(
		frappe.has_permission("File", "create")
	)


def _removable(rows):
	"""A function row -> whether the signed-in person may remove that file (see remove_file); each
	attached record is looked at once."""
	user = frappe.session.user
	seen: dict[tuple, bool] = {}

	def open_for(doctype, name):
		key = (doctype, name)
		if key not in seen:
			seen[key] = _record_open_for_change(doctype, name)
		return seen[key]

	def may(row):
		doctype, name = row.get("attached_to_doctype"), row.get("attached_to_name")
		if doctype not in REMOVABLE_ON or not name:
			return False
		if not open_for(doctype, name):
			return False
		return row.get("owner") == user or _may_write(doctype, name)

	return may


def _record_open_for_change(doctype, name):
	"""The attached record still takes changes: not submitted (a project or a task never is)."""
	if doctype in _NEVER_SUBMITTED:
		return True
	return frappe.db.get_value(doctype, name, "docstatus") == 0


def _may_write(doctype, name):
	if not frappe.db.exists(doctype, name):
		return False
	return bool(frappe.has_permission(doctype, "write", doc=frappe.get_doc(doctype, name)))


def _project(project):
	doc = frappe.get_doc("Project", project)
	doc.check_permission("read")
	return doc


def _task_of_project(project, task):
	task_doc = frappe.get_doc("Task", task)
	task_doc.check_permission("read")
	if task_doc.project != project:
		frappe.throw(_("That task is not on this project."), frappe.DoesNotExistError)
	return task_doc


def _task_ids(project):
	"""The project's tasks the person can see. One project's tasks: bounded by the project."""
	if not frappe.has_permission("Task", "read"):
		return []
	return frappe.get_list("Task", filters={"project": project}, pluck="name", limit_page_length=0)


def _progress_entries(tasks):
	"""{entry: task} for the progress entries of these tasks (their photos are the task's)."""
	if not tasks or not frappe.has_permission("Task Progress Entry", "read"):
		return {}
	return {
		e.name: e.task
		for e in frappe.get_list(
			"Task Progress Entry",
			filters={"task": ["in", list(tasks)]},
			fields=["name", "task"],
			limit_page_length=0,
		)
	}


def _counts_by(doctype, names, images=False):
	"""{attached_to_name: how many files} for these records, counted in the database."""
	if not names:
		return {}
	rows = frappe.get_list(
		"File",
		filters=_file_filters(doctype, names),
		or_filters=IMAGE_OR_FILTERS if images else None,
		fields=["attached_to_name", {"COUNT": "name", "as": "n"}],
		group_by="attached_to_name",
		limit_page_length=0,
	)
	return {r.attached_to_name: cint(r.n) for r in rows}


def _task_counts(task_ids):
	"""({task: files}, {task: photos}) over these tasks, every file counted."""
	files = _counts_by("Task", task_ids)
	entries = _progress_entries(task_ids)
	photos = {}
	for entry, n in _counts_by("Task Progress Entry", entries, images=True).items():
		task = entries.get(entry)
		photos[task] = photos.get(task, 0) + n
	return files, photos


def _work_package_names(names):
	names = [n for n in set(names) if n]
	if not names:
		return {}
	return dict(
		frappe.get_all(
			"Work Package",
			filters={"name": ["in", names]},
			fields=["name", "work_package_name"],
			as_list=True,
		)
	)


@frappe.whitelist()
def get_documents(project: str) -> dict:
	"""The Documents screen's top level: how many files the project and its tasks hold. The rows
	come from list_project_files and list_task_folders."""
	doc = _project(project)
	task_ids = _task_ids(doc.name)
	files, photos = _task_counts(task_ids)
	project_files = _counts_by("Project", [doc.name]).get(doc.name, 0)
	return {
		"project": doc.name,
		"project_name": doc.project_name or doc.name,
		"project_files": project_files,
		"task_files": sum(files.values()),
		"task_photos": sum(photos.values()),
		"task_folders": len(set(files) | set(photos)),
		"can_upload": _may_upload(doc),
	}


@frappe.whitelist()
def list_project_files(
	project: str, start: int = 0, page_length: int = 20, search: str | None = None
) -> dict:
	"""The project's own files, newest first, a page at a time; search by file name."""
	doc = _project(project)
	page = get_page(
		"File",
		fields=FILE_FIELDS,
		filters=_file_filters("Project", [doc.name]),
		search=search,
		search_fields=("file_name",),
		order_by="creation desc",
		start=start,
		page_length=page_length,
	)
	page["rows"] = _shape(page["rows"])
	return page


@frappe.whitelist()
def list_task_folders(project: str, start: int = 0, page_length: int = 20) -> dict:
	"""A folder per task that has files or progress photos, a page at a time, a work package's
	tasks together; each with its counts."""
	doc = _project(project)
	task_ids = _task_ids(doc.name)
	files, photos = _task_counts(task_ids)
	with_files = sorted(set(files) | set(photos))
	if not with_files:
		return page_of([], start, page_length)
	page = get_page(
		"Task",
		fields=["name", "subject", "work_package"],
		filters={"name": ["in", with_files]},
		order_by="work_package asc, creation asc",
		start=start,
		page_length=page_length,
	)
	wp = _work_package_names(t.work_package for t in page["rows"])
	page["rows"] = [
		{
			"task": t.name,
			"subject": t.subject or t.name,
			"work_package_name": wp.get(t.work_package) or "",
			"files": files.get(t.name, 0),
			"photos": photos.get(t.name, 0),
		}
		for t in page["rows"]
	]
	return page


@frappe.whitelist()
def get_task_documents(project: str, task: str) -> dict:
	"""One task's folder: its name and how many files and progress photos it holds. The rows come
	from list_task_files and list_task_photos."""
	doc = _project(project)
	task_doc = _task_of_project(doc.name, task)
	files, photos = _task_counts([task_doc.name])
	wp = _work_package_names([task_doc.get("work_package")])
	return {
		"task": task_doc.name,
		"subject": task_doc.subject or task_doc.name,
		"work_package_name": wp.get(task_doc.get("work_package")) or "",
		"files": files.get(task_doc.name, 0),
		"photos": photos.get(task_doc.name, 0),
		"can_upload": _may_upload(task_doc),
	}


@frappe.whitelist()
def list_task_files(project: str, task: str, start: int = 0, page_length: int = 20) -> dict:
	"""One task's own files, newest first, a page at a time."""
	doc = _project(project)
	task_doc = _task_of_project(doc.name, task)
	page = get_page(
		"File",
		fields=FILE_FIELDS,
		filters=_file_filters("Task", [task_doc.name]),
		order_by="creation desc",
		start=start,
		page_length=page_length,
	)
	page["rows"] = _shape(page["rows"])
	return page


@frappe.whitelist()
def list_task_photos(project: str, task: str, start: int = 0, page_length: int = 20) -> dict:
	"""The photos a task's progress updates carried, newest first, a page at a time."""
	doc = _project(project)
	task_doc = _task_of_project(doc.name, task)
	entries = _progress_entries([task_doc.name])
	if not entries:
		return page_of([], start, page_length)
	start, page_length = page_args(start, page_length)
	filters = _file_filters("Task Progress Entry", entries)
	rows = frappe.get_list(
		"File",
		filters=filters,
		or_filters=IMAGE_OR_FILTERS,
		fields=FILE_FIELDS,
		order_by="creation desc",
		limit_start=start,
		limit_page_length=page_length + 1,
	)
	has_more = len(rows) > page_length
	rows = rows[:page_length]
	total = sum(_counts_by("Task Progress Entry", entries, images=True).values())

	shown = {r.attached_to_name for r in rows}
	info = (
		{
			e.name: e
			for e in frappe.get_list(
				"Task Progress Entry",
				filters={"name": ["in", list(shown)]},
				fields=["name", "entry_date", "cumulative_progress", "narrative"],
			)
		}
		if shown
		else {}
	)
	out = _shape(rows)
	for p, row in zip(out, rows, strict=True):
		entry = info.get(row.attached_to_name)
		p["entry_date"] = str(entry.entry_date) if entry and entry.entry_date else None
		p["progress"] = entry.cumulative_progress if entry else None
		p["caption"] = (entry.narrative if entry else None) or task_doc.subject
	return {"rows": out, "has_more": has_more, "total": total}


def _belongs_to(row, project):
	"""Whether a File is one of the project's documents: on the project, one of its tasks, or one
	of its tasks' progress entries."""
	if row.attached_to_doctype == "Project":
		return row.attached_to_name == project
	task = row.attached_to_name
	if row.attached_to_doctype == "Task Progress Entry":
		task = frappe.db.get_value("Task Progress Entry", row.attached_to_name, "task")
	elif row.attached_to_doctype != "Task":
		return False
	return bool(task) and frappe.db.get_value("Task", task, "project") == project


@frappe.whitelist()
def get_document(project: str, file: str) -> dict:
	"""One of the project's documents, for the viewer."""
	doc = _project(project)
	if not frappe.db.exists("File", file):
		frappe.throw(_("Document not found."), frappe.DoesNotExistError)
	row = frappe.get_doc("File", file)
	row.check_permission("read")
	if row.is_folder or not _belongs_to(row, doc.name):
		frappe.throw(_("Document not found."), frappe.DoesNotExistError)

	out = _shape([row])[0]
	out["attached_to_doctype"] = row.attached_to_doctype
	out["task"] = None
	if row.attached_to_doctype == "Task":
		out["task"] = row.attached_to_name
	elif row.attached_to_doctype == "Task Progress Entry":
		out["task"] = frappe.db.get_value("Task Progress Entry", row.attached_to_name, "task")
	out["task_subject"] = frappe.db.get_value("Task", out["task"], "subject") if out["task"] else None
	return out


@frappe.whitelist(methods=["POST"])
def remove_file(file: str) -> dict:
	"""Remove one file: a project's document (on the project, one of its tasks or their progress
	updates) or a photo on an expense. Allowed to whoever added it or may change the record it is
	attached to, while that record is not submitted (a project or a task never is). Deleted as the
	person, so Frappe's own File rules apply as well."""
	if not file or not isinstance(file, str) or not frappe.db.exists("File", file):
		frappe.throw(_("Document not found."), frappe.DoesNotExistError)
	row = frappe.get_doc("File", file)
	row.check_permission("read")
	if row.is_folder or row.attached_to_doctype not in REMOVABLE_ON or not row.attached_to_name:
		frappe.throw(_("This file cannot be removed here."), frappe.PermissionError)
	if row.attached_to_doctype != "Expense Entry":
		project = _project_of(row)
		if not project or not _belongs_to(row, project):
			frappe.throw(_("Document not found."), frappe.DoesNotExistError)
		_project(project)
	if not _record_open_for_change(row.attached_to_doctype, row.attached_to_name):
		frappe.throw(_("The record this file is on is submitted, so its files stay."))
	if not _removable([row])(row):
		frappe.throw(
			_("Only the person who added it, or who may change its record, may remove it."),
			frappe.PermissionError,
		)
	frappe.delete_doc("File", row.name)  # as the person: Frappe checks delete on the File too
	return {"removed": row.name}


def _project_of(row):
	"""The project a project document belongs to (on the project, a task or a progress update)."""
	if row.attached_to_doctype == "Project":
		return row.attached_to_name
	task = row.attached_to_name
	if row.attached_to_doctype == "Task Progress Entry":
		task = frappe.db.get_value("Task Progress Entry", row.attached_to_name, "task")
	return frappe.db.get_value("Task", task, "project") if task else None

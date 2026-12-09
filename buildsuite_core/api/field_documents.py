# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field (/field): a project's documents on the phone, read-only (prototype
SiteDocumentsFlow and SiteDocumentViewerView). The same files the full app shows:

	the project's own files         File rows attached to the Project (its Attachments tab)
	Task files, a folder per task   File rows attached to the Task (TaskAttachments) and the
	                                photos on its Task Progress Entries

The project home's Documents tile (api.field._documents) counts the project's and its tasks'
files. Files are read with frappe.get_list, so File's own permission rules apply: someone sees a
private file only if they may read the record it is attached to (or it is theirs)."""

import frappe
from frappe import _
from frappe.utils import cint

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
# A project's own files on one screen; the full app pages beyond this.
MAX_FILES = 500


def _is_image(row):
	url = (row.get("file_url") or row.get("file_name") or "").split("?")[0]
	return url.rsplit(".", 1)[-1].lower() in IMAGE_EXTS


def _files(doctype, names, order_by="creation desc", limit=MAX_FILES):
	if not names:
		return []
	return frappe.get_list(
		"File",
		filters={"attached_to_doctype": doctype, "attached_to_name": ["in", list(names)], "is_folder": 0},
		fields=FILE_FIELDS,
		order_by=order_by,
		limit_page_length=limit,
	)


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
		}
		for r in rows
	]


def _project(project):
	doc = frappe.get_doc("Project", project)
	doc.check_permission("read")
	return doc


def _tasks(project):
	if not frappe.has_permission("Task", "read"):
		return []
	return frappe.get_list(
		"Task",
		filters={"project": project},
		fields=["name", "subject", "work_package"],
		order_by="creation asc",
		limit_page_length=0,
	)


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
	"""The Documents screen's top level: the project's own files, newest first, and a folder per
	task that has files or progress photos."""
	doc = _project(project)
	tasks = _tasks(doc.name)
	task_ids = [t.name for t in tasks]
	entries = _progress_entries(task_ids)

	files_by_task, photos_by_task = {}, {}
	for f in _files("Task", task_ids, limit=0):
		files_by_task[f.attached_to_name] = files_by_task.get(f.attached_to_name, 0) + 1
	for f in _files("Task Progress Entry", entries, limit=0):
		if _is_image(f):
			task = entries.get(f.attached_to_name)
			photos_by_task[task] = photos_by_task.get(task, 0) + 1

	wp = _work_package_names(t.work_package for t in tasks)
	folders = [
		{
			"task": t.name,
			"subject": t.subject or t.name,
			"work_package_name": wp.get(t.work_package) or "",
			"files": files_by_task.get(t.name, 0),
			"photos": photos_by_task.get(t.name, 0),
		}
		for t in tasks
		if files_by_task.get(t.name) or photos_by_task.get(t.name)
	]
	return {
		"project": doc.name,
		"project_name": doc.project_name or doc.name,
		"files": _shape(_files("Project", [doc.name])),
		"task_folders": folders,
	}


@frappe.whitelist()
def get_task_documents(project: str, task: str) -> dict:
	"""One task's folder: its files and the photos its progress updates carried, newest first."""
	doc = _project(project)
	task_doc = frappe.get_doc("Task", task)
	task_doc.check_permission("read")
	if task_doc.project != doc.name:
		frappe.throw(_("That task is not on this project."), frappe.DoesNotExistError)

	entries = {}
	if frappe.has_permission("Task Progress Entry", "read"):
		entries = {
			e.name: e
			for e in frappe.get_list(
				"Task Progress Entry",
				filters={"task": task_doc.name},
				fields=["name", "entry_date", "cumulative_progress", "narrative"],
				limit_page_length=0,
			)
		}
	photo_rows = [f for f in _files("Task Progress Entry", entries, limit=0) if _is_image(f)]
	photos = _shape(photo_rows)
	for p, row in zip(photos, photo_rows, strict=True):
		entry = entries.get(row.attached_to_name)
		p["entry_date"] = str(entry.entry_date) if entry and entry.entry_date else None
		p["progress"] = entry.cumulative_progress if entry else None
		p["caption"] = (entry.narrative if entry else None) or task_doc.subject
	wp = _work_package_names([task_doc.get("work_package")])
	return {
		"task": task_doc.name,
		"subject": task_doc.subject or task_doc.name,
		"work_package_name": wp.get(task_doc.get("work_package")) or "",
		"files": _shape(_files("Task", [task_doc.name], limit=0)),
		"photos": photos,
	}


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

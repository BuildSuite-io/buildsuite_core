// The "File progress entry" dialog of TaskDetailView: its form, checks, picked files and save.
// Replaces the previous route-jump to /app/progress-entries/new. Keeps the user on the task home;
// after the save the page's task and entries reload so the progress card updates immediately.
// `props` is the page's (props.id is the task); `task` its loaded task; `taskResource` and
// `entriesResource` the page's reads; `progressScope` the dialog's ExtensionFormScope; `measure`
// taskMeasure(task) and `qtyNow` the quantity done so far, on a task measured in a quantity (the
// entry then takes the quantity and the server works the percentage out from it).
import { ref, reactive, computed, watch } from "vue";
import { useSessionStore } from "@/stores/session";
import { useFormErrors } from "@/composables/useFormErrors";
import { refusedByExtension } from "@/composables/useTaskDependencies";
import FileUploadHandler from "frappe-ui-file-upload-handler";
import { showToast } from "@/utils/appToast";
import { localToday } from "@/utils/pettyCash";
import { __ } from "@/utils/translate";
import { fmtQty, pctFromQty } from "@/utils/progressMeasure";

export function useTaskProgressEntry(
	props,
	{ task, taskResource, entriesResource, adapter, userName, progressScope, measure, qtyNow }
) {
	const byQty = () => !!measure?.value?.byQty;
	const session = useSessionStore();
	const filingProgress = ref(false);
	const savingProgress = ref(false);
	const progressForm = reactive({
		entryDate: "",
		enteredBy: "",
		progressPct: 0,
		progressQty: 0,
		narrative: "",
		skilledLabour: 0,
		unskilledLabour: 0,
		weather: "",
		blockerFlag: false,
		blockerNote: "",
	});
	const enteredByName = computed(() => userName(progressForm.enteredBy) || "—");
	const enteredByRole = computed(
		() => (progressForm.enteredBy === session.user ? session.access?.persona : "") || ""
	);

	// --- Progress entry modal error handling ---
	const {
		errors: progressErrors,
		applyServerErrors: applyProgressErrors,
		setErrors: setProgressErrors,
		clearError: clearProgressError,
	} = useFormErrors({
		cumulative_progress: "progressPct",
		progress_qty: "progressQty",
		entry_date: "entryDate",
		blocker_detail: "blockerNote",
	});

	// Pending attachments — files the user picked but haven't been persisted yet
	// (the entry record doesn't exist until save). On save we mint the entry
	// first, then upload each pending file against the new entry.
	const pendingAttachments = ref([]); // [{ fileName, mime, size, url }]

	function onProgressFilesPicked(ev) {
		const files = Array.from(ev.target.files || []);
		for (const f of files) {
			// Camera capture on iOS sometimes gives an empty filename — synthesize
			// one keyed by timestamp so the row still reads sensibly.
			const fileName =
				f.name && f.name.trim()
					? f.name
					: `photo-${new Date().toISOString().replace(/[:.]/g, "-")}.jpg`;
			pendingAttachments.value.push({
				fileName,
				mime: f.type || "application/octet-stream",
				size: f.size,
				url: URL.createObjectURL(f), // local preview only
				file: f, // the real File — uploaded via Frappe on save
			});
		}
		// Reset the input so picking the same file twice in a row still fires.
		if (ev.target) ev.target.value = "";
	}
	function removePendingAttachment(idx) {
		const att = pendingAttachments.value[idx];
		if (att?.url) {
			try {
				URL.revokeObjectURL(att.url);
			} catch (_) {
				/* tolerate non-blob */
			}
		}
		pendingAttachments.value.splice(idx, 1);
	}
	function clearPendingAttachments() {
		for (const a of pendingAttachments.value) {
			if (a?.url) {
				try {
					URL.revokeObjectURL(a.url);
				} catch (_) {
					/* tolerate non-blob */
				}
			}
		}
		pendingAttachments.value = [];
	}

	function resetProgressForm() {
		progressForm.entryDate = localToday(); // the user's today (toISOString is the UTC date)
		progressForm.enteredBy = session.user && session.user !== "Guest" ? session.user : "";
		progressForm.progressPct = task.value?.progress ?? 0;
		progressForm.progressQty = qtyNow?.value ?? 0;
		progressForm.narrative = "";
		progressForm.skilledLabour = 0;
		progressForm.unskilledLabour = 0;
		progressForm.weather = "";
		progressForm.blockerFlag = false;
		progressForm.blockerNote = "";
		setProgressErrors({});
		clearPendingAttachments();
	}

	// Ticking Blocker defaults the entry to the task's current progress (a blocked day
	// usually adds none); a value already above it is kept.
	watch(
		() => progressForm.blockerFlag,
		(on) => {
			if (byQty()) {
				const floorQty = Number(qtyNow?.value) || 0;
				const qty = Number(progressForm.progressQty);
				if (on && (progressForm.progressQty === "" || Number.isNaN(qty) || qty < floorQty))
					progressForm.progressQty = floorQty;
				return;
			}
			const floor = Number(task.value?.progress) || 0;
			const pct = Number(progressForm.progressPct);
			if (on && (progressForm.progressPct === "" || Number.isNaN(pct) || pct < floor))
				progressForm.progressPct = floor;
		}
	);

	function fileProgressEntry() {
		if (!task.value) return;
		resetProgressForm();
		filingProgress.value = true;
	}
	function cancelProgressEntry() {
		clearPendingAttachments();
		filingProgress.value = false;
	}
	function validateQuantity(e) {
		// validateProgressEntry, in the task's unit.
		const { uom, total } = measure.value;
		const qty = Number(progressForm.progressQty);
		const floor = Number(qtyNow?.value) || 0;
		const now = `${fmtQty(floor)} ${uom}`;
		if (progressForm.progressQty === "" || Number.isNaN(qty) || qty < 0 || qty > total) {
			e.progressQty = __("Between 0 and {0} {1}", [fmtQty(total), uom]);
		} else if (progressForm.blockerFlag) {
			if (qty < floor)
				e.progressQty = __(
					"A blocked day can't lower progress — enter the current {0} or more.",
					[now]
				);
		} else if (qty <= 0) {
			e.progressQty = __(
				"A progress entry can't be zero — record the quantity actually done."
			);
		} else if (qty <= floor) {
			e.progressQty = __(
				"Progress must increase — enter more than the current {0}. Entries are cumulative.",
				[now]
			);
		}
	}
	function validateProgressEntry() {
		const e = {};
		if (byQty()) {
			validateQuantity(e);
			if (progressForm.blockerFlag && !progressForm.blockerNote.trim()) {
				e.blockerNote = __("Describe the blocker");
			}
			setProgressErrors(e);
			return Object.keys(e).length === 0;
		}
		const pct = Number(progressForm.progressPct);
		const floor = Number(task.value?.progress) || 0;
		if (Number.isNaN(pct) || pct > 100) {
			e.progressPct = __("Progress must be between 0 and 100");
		} else if (progressForm.blockerFlag) {
			// A blocked day may keep the current progress (even 0%), never lower it.
			if (pct < floor)
				e.progressPct = __(
					"A blocked day can't lower progress — enter the current {0}% or more.",
					[floor]
				);
		} else if (pct <= 0) {
			e.progressPct = __(
				"A progress entry can't be 0% — record the progress actually made."
			);
		} else if (pct <= floor) {
			// Progress is cumulative + strictly increasing — it must exceed the current value.
			e.progressPct = __(
				"Progress must increase — enter a value above the current {0}%. Entries are cumulative.",
				[floor]
			);
		}
		if (progressForm.blockerFlag && !progressForm.blockerNote.trim()) {
			e.blockerNote = __("Describe the blocker");
		}
		setProgressErrors(e);
		return Object.keys(e).length === 0;
	}
	async function saveProgressEntry() {
		if (!validateProgressEntry()) return;
		const payload = {
			task: props.id,
			entry_date: progressForm.entryDate,
			cumulative_progress: byQty()
				? pctFromQty(progressForm.progressQty, measure.value.total)
				: progressForm.progressPct,
			// the quantity done, on a task measured in one: the server works the % out from it
			...(byQty() ? { progress_qty: progressForm.progressQty } : {}),
			narrative: progressForm.narrative,
			skilled: progressForm.skilledLabour,
			unskilled: progressForm.unskilledLabour,
			weather: progressForm.weather,
			blocker: progressForm.blockerFlag ? 1 : 0,
			blocker_detail: progressForm.blockerNote,
		};
		const refused = await refusedByExtension(progressScope.value, payload, progressForm);
		if (refused) {
			showToast(refused.message || __("An extension refused this entry."), "error");
			return;
		}
		savingProgress.value = true;
		try {
			const entry = await adapter.create("Task Progress Entry", payload);
			await progressScope.value?.ext.afterSave(entry, { isNew: true });

			// Upload any pending attachments against the new entry via Frappe's
			// native File pipeline (creates File docs attached_to the TPE). A failed
			// upload is reported per-file but doesn't unwind the already-filed entry.
			for (const f of pendingAttachments.value) {
				if (!f.file) continue;
				try {
					await new FileUploadHandler().upload(f.file, {
						doctype: "Task Progress Entry",
						docname: entry.name,
						private: true,
					});
				} catch (uploadErr) {
					showToast(__("Filed entry, but failed to attach {0}", [f.fileName]), "error");
					console.error("attachment upload failed:", uploadErr);
				}
			}
			// Clear local ref WITHOUT revoking blob URLs
			pendingAttachments.value = [];
			filingProgress.value = false;

			// Refresh task and entries list
			await Promise.all([taskResource.value?.reload?.(), entriesResource.fetch()]);
			showToast(__("Progress entry filed"));
		} catch (err) {
			const summary = applyProgressErrors(err);
			showToast(summary ?? __("Failed to file progress entry"), "error");
			console.error("saveProgressEntry failed:", err);
		} finally {
			savingProgress.value = false;
		}
	}

	return {
		filingProgress,
		savingProgress,
		progressForm,
		enteredByName,
		enteredByRole,
		progressErrors,
		clearProgressError,
		pendingAttachments,
		onProgressFilesPicked,
		removePendingAttachment,
		fileProgressEntry,
		cancelProgressEntry,
		saveProgressEntry,
	};
}

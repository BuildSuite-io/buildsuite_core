// Schedule snapshots for ScheduleView: the auto-captured Undo stack and the user-saved
// Revisions. `loadSchedule`, `flashError` and `confirmDialog` are the page's; Undo and Restore
// reload the schedule through it (which refreshes the snapshot lists).
import { ref, computed } from "vue";
import {
	undoLast,
	listSnapshots,
	saveRevision,
	restoreSnapshot,
	deleteSnapshot,
} from "@/utils/scheduleApi";
import { parseFrappeError } from "@/utils/frappeError";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

export function useScheduleSnapshots({
	selectedProject,
	loadSchedule,
	flashError,
	confirmDialog,
}) {
	const undoSnaps = ref([]); // auto-captured Undo stack (newest first)
	const revisions = ref([]); // user-saved Revision snapshots
	const newRevisionLabel = ref("");
	const snapBusy = ref(false);
	const undoCount = computed(() => undoSnaps.value.length);

	async function refreshSnapshots() {
		if (!selectedProject.value) {
			undoSnaps.value = [];
			revisions.value = [];
			return;
		}
		const project = selectedProject.value;
		try {
			const all = await listSnapshots(project);
			if (project !== selectedProject.value) return; // switched project meanwhile
			undoSnaps.value = all.filter((s) => s.kind === "Undo");
			revisions.value = all.filter((s) => s.kind === "Revision");
		} catch {
			/* non-fatal — leave existing lists */
		}
	}

	async function onUndo() {
		if (!undoCount.value || snapBusy.value) return;
		snapBusy.value = true;
		try {
			const res = await undoLast(selectedProject.value);
			if (res?.undone) {
				await loadSchedule(); // reloads + refreshes snapshots
				showToast(
					__("Undone: {0} ({1} tasks)", [res.label || __("last cascade"), res.changed])
				);
			}
		} catch (err) {
			flashError(parseFrappeError(err).summary || __("Undo failed."));
		} finally {
			snapBusy.value = false;
		}
	}

	async function onSaveRevision() {
		const label = newRevisionLabel.value.trim();
		if (!label) {
			flashError(__("Give the revision a name first."));
			return;
		}
		snapBusy.value = true;
		try {
			await saveRevision(selectedProject.value, label);
			newRevisionLabel.value = "";
			await refreshSnapshots();
			showToast(__('Saved revision "{0}".', [label]));
		} catch (err) {
			flashError(parseFrappeError(err).summary || __("Could not save revision."));
		} finally {
			snapBusy.value = false;
		}
	}

	async function onRestoreRevision(snap) {
		const ok = await confirmDialog({
			title: __("Restore revision?"),
			message: __(
				'Restore the schedule to "{0}"? Current dates are saved to Undo first, so you can revert this.',
				[snap.label]
			),
			confirmLabel: __("Restore"),
		});
		if (!ok) return;
		snapBusy.value = true;
		try {
			await restoreSnapshot(snap.name);
			await loadSchedule(); // reloads + refreshes snapshots
			showToast(__('Restored "{0}".', [snap.label]));
		} catch (err) {
			flashError(parseFrappeError(err).summary || __("Restore failed."));
		} finally {
			snapBusy.value = false;
		}
	}

	async function onDeleteRevision(snap) {
		const ok = await confirmDialog({
			title: __("Delete revision?"),
			message: __('Delete the saved revision "{0}"? This does not change the schedule.', [
				snap.label,
			]),
			confirmLabel: __("Delete"),
			destructive: true,
		});
		if (!ok) return;
		try {
			await deleteSnapshot(snap.name);
			await refreshSnapshots();
		} catch (err) {
			flashError(parseFrappeError(err).summary || __("Could not delete revision."));
		}
	}

	return {
		revisions,
		newRevisionLabel,
		snapBusy,
		undoCount,
		refreshSnapshots,
		onUndo,
		onSaveRevision,
		onRestoreRevision,
		onDeleteRevision,
	};
}

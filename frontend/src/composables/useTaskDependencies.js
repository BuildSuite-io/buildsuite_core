// Task dependencies for TaskDetailView: Connections-style cards (prototype S135). Predecessors are
// stored on Task.depends_on; successors are inferred (reverse query). + Add opens the modal in
// pred / succ direction; per-row edit (type + lag) / delete. `props` is the page's (props.id is the
// task); `task` its loaded task; `depScope` the dependency dialog's ExtensionFormScope.
import { ref, reactive, computed, watch } from "vue";
import {
	getTaskDependencies,
	addTaskPredecessor,
	removeTaskPredecessor,
} from "@/utils/scheduleApi";
import { showToast } from "@/utils/appToast";
import { isPermissionDenied } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

/** Run an extension scope's beforeSave (required rules, FieldErrors, hooks). Returns the error that refuses
 *  the save, or null. */
export async function refusedByExtension(scope, payload, form) {
	try {
		await scope?.ext.beforeSave(payload, form);
		return null;
	} catch (err) {
		return err;
	}
}

export function useTaskDependencies(props, { task, depScope }) {
	const deps = ref({ predecessors: [], successors: [] });

	async function loadDeps() {
		if (!props.id) {
			deps.value = { predecessors: [], successors: [] };
			return;
		}
		try {
			deps.value = await getTaskDependencies(props.id);
		} catch (err) {
			// Refused (no read on the task): the page shows its access-denied screen, no toast on top.
			if (!isPermissionDenied(err))
				showToast(err.message || __("Failed to load dependencies"), "error");
		}
	}
	watch(() => props.id, loadDeps, { immediate: true });

	// Add/edit modal. role: 'pred' (other task is the predecessor of this one) or
	// 'succ' (other task is the successor — i.e. this task is ITS predecessor).
	const depModalOpen = ref(false);
	const depSaving = ref(false);
	const depForm = reactive({
		mode: "add-pred",
		role: "pred",
		otherTaskId: "",
		otherSubject: "",
		dependency_type: "FS",
		lag: 0,
		error: "",
	});

	function openAddPredecessor() {
		Object.assign(depForm, {
			mode: "add-pred",
			role: "pred",
			otherTaskId: "",
			otherSubject: "",
			dependency_type: "FS",
			lag: 0,
			error: "",
		});
		depModalOpen.value = true;
	}
	function openAddSuccessor() {
		Object.assign(depForm, {
			mode: "add-succ",
			role: "succ",
			otherTaskId: "",
			otherSubject: "",
			dependency_type: "FS",
			lag: 0,
			error: "",
		});
		depModalOpen.value = true;
	}
	function openEditDep(dep, role) {
		Object.assign(depForm, {
			mode: "edit",
			role,
			otherTaskId: dep.task,
			otherSubject: dep.subject || dep.task,
			dependency_type: dep.dependency_type || "FS",
			lag: Number(dep.lag_days) || 0,
			error: "",
		});
		depModalOpen.value = true;
	}
	async function saveDep() {
		depForm.error = "";
		if (!depForm.otherTaskId) {
			depForm.error = __("Pick a task.");
			return;
		}
		const depPayload = {
			task: props.id,
			other_task_id: depForm.otherTaskId,
			role: depForm.role,
			dependency_type: depForm.dependency_type,
			lag: Number(depForm.lag) || 0,
		};
		const refused = await refusedByExtension(depScope.value, depPayload, depForm);
		if (refused) {
			depForm.error = refused.message || __("An extension refused this dependency.");
			return;
		}
		depSaving.value = true;
		try {
			// pred: this depends on other -> edge other -> this  => add_task_predecessor(this, other)
			// succ: other depends on this  -> edge this -> other  => add_task_predecessor(other, this)
			if (depForm.role === "pred") {
				await addTaskPredecessor(
					props.id,
					depForm.otherTaskId,
					depForm.dependency_type,
					Number(depForm.lag) || 0
				);
			} else {
				await addTaskPredecessor(
					depForm.otherTaskId,
					props.id,
					depForm.dependency_type,
					Number(depForm.lag) || 0
				);
			}
			await loadDeps();
			await depScope.value?.ext.afterSave(depPayload, { isNew: depForm.mode !== "edit" });
			depModalOpen.value = false;
			showToast(__("Dependency saved"));
		} catch (err) {
			depForm.error = err.message || __("Failed to save dependency");
		} finally {
			depSaving.value = false;
		}
	}
	async function deleteDep(dep, role) {
		try {
			if (role === "pred") await removeTaskPredecessor(props.id, dep.task);
			else await removeTaskPredecessor(dep.task, props.id);
			await loadDeps();
			showToast(__("Dependency removed"));
		} catch (err) {
			showToast(err.message || __("Failed to remove dependency"), "error");
		}
	}

	const depPickerFilters = computed(() =>
		task.value?.projectId
			? [
					["project", "=", task.value.projectId],
					["name", "!=", props.id],
			  ]
			: [["name", "!=", props.id]]
	);

	return {
		deps,
		depModalOpen,
		depSaving,
		depForm,
		openAddPredecessor,
		openAddSuccessor,
		openEditDep,
		saveDep,
		deleteDep,
		depPickerFilters,
	};
}

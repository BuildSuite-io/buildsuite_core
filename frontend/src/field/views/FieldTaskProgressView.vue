<script setup>
// Update progress on one task (prototype SiteTaskProgressView, S231): the task and its current %
// as read-only context, a stepper for the new cumulative %, a note, photos, and a bottom Submit.
//
// The entry is a Task Progress Entry made through Frappe's insert, as the full app files one
// (NewTaskProgressEntryView), so its rules stay in the entry's controller: progress only goes
// up, never past 100%, nothing on a completed task, nothing while a predecessor is open. A
// refusal shows as a toast. Photos are uploaded onto the saved entry.
//
// Opened from My tasks today the link carries ?from=today, and after submitting it goes back
// there (as the shell's Back does); otherwise to the project's My tasks.
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import FieldForm from "../components/FieldForm.vue";
import FieldStepper from "../components/FieldStepper.vue";
import FieldPhotoStrip from "../components/FieldPhotoStrip.vue";
import { uploadSitePhotos } from "../photos";
import { rememberProject } from "../useProjectName";
import { getFieldTask } from "@/data/fieldTasksApi";
import { insertRecord } from "@/data/doctypeRecordApi";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

const props = defineProps({
	projectId: { type: String, required: true },
	taskId: { type: String, required: true },
});
const route = useRoute();
const router = useRouter();

const task = ref(null);
const loading = ref(true);
const pct = ref(0);
const note = ref("");
const photos = ref([]);
const busy = ref(false);

async function load() {
	loading.value = true;
	try {
		task.value = await getFieldTask(props.taskId);
		pct.value = Math.round(task.value.progress || 0);
		if (task.value.project) rememberProject(task.value.project, task.value.project_name);
	} catch {
		task.value = null;
	} finally {
		loading.value = false;
	}
}
watch(() => props.taskId, load, { immediate: true });

const current = computed(() => Math.round(task.value?.progress || 0));
// A progress entry has to increase the task's progress (the entry's own rule), so a note or
// photos alone cannot be filed.
const blockNote = computed(() => {
	if (!task.value) return "";
	if (task.value.completed) return __("This task is completed.");
	if (!task.value.can_file) return __("You cannot file progress on this task.");
	return "";
});

function localToday() {
	const d = new Date();
	const pad = (n) => String(n).padStart(2, "0");
	return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

const backTo = computed(() =>
	route.query.from === "today" ? "/tasks" : `/p/${encodeURIComponent(props.projectId)}/tasks`
);

async function submit() {
	busy.value = true;
	let entry;
	try {
		entry = await insertRecord({
			doctype: "Task Progress Entry",
			task: props.taskId,
			entry_date: localToday(),
			cumulative_progress: pct.value,
			narrative: note.value.trim(),
		});
	} catch (err) {
		showToast(err.message, "error");
		busy.value = false;
		return;
	}
	try {
		await uploadSitePhotos(photos.value, "Task Progress Entry", entry.name);
	} catch {
		showToast(__("Progress saved, but the photos could not be uploaded."), "error");
	}
	busy.value = false;
	showToast(__("Progress saved — {0}%", [pct.value]));
	router.push(backTo.value);
}
</script>

<template>
	<p v-if="loading && !task" class="px-4 py-5 text-sm text-ink-500">{{ __("Loading…") }}</p>
	<FieldForm
		v-else-if="task"
		:context="[
			{ label: __('Task'), value: task.subject },
			{ label: __('Project'), value: task.project_name || '' },
			{ label: __('Current'), value: __('{0}% complete', [current]) },
		]"
		:primary-label="__('Submit progress')"
		:disabled="!!blockNote || pct <= current"
		:block-note="blockNote"
		:busy="busy"
		@submit="submit"
	>
		<div>
			<label class="block text-sm font-medium text-ink-700 mb-3 text-center">{{
				__("New cumulative progress")
			}}</label>
			<FieldStepper
				v-model="pct"
				:min="0"
				:max="100"
				:step="5"
				unit="%"
				:quick-chips="[25, 50, 75, 100]"
			/>
		</div>

		<div>
			<label class="block text-sm font-medium text-ink-700 mb-2" for="field-progress-note">{{
				__("Note")
			}}</label>
			<textarea
				id="field-progress-note"
				v-model="note"
				rows="3"
				:placeholder="__('What moved today?')"
				class="w-full px-4 py-3 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
			></textarea>
		</div>

		<div>
			<label class="block text-sm font-medium text-ink-700 mb-2">{{
				__("Site photos")
			}}</label>
			<FieldPhotoStrip v-model="photos" :label="__('Capture photo')" />
		</div>
	</FieldForm>
	<div v-else class="px-4 py-10 text-center text-base text-ink-500">
		{{ __("Task not found.") }}
	</div>
</template>

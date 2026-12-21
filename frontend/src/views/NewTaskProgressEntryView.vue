<script setup>
import { reactive, ref, computed, watch } from "vue";
import { useRouter, useRoute } from "vue-router";
import { createDataAdapter } from "@/data/adapters";
import { useDocTypeList } from "@/composables/useDocTypeList";
import { showToast } from "@/utils/appToast";
import { localToday } from "@/utils/pettyCash";
// Custom Fields, controls and save hooks an installed app adds to this form (sdk/useExtensionFields).
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import { useExtensionFields } from "@/sdk/useExtensionFields";
import { __ } from "@/utils/translate";
import { useFormErrors } from "@/composables/useFormErrors";
import { usePermissions } from "@/composables/usePermissions";
import FileUploadHandler from "frappe-ui-file-upload-handler";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import ProgressDoneField from "@/components/task/ProgressDoneField.vue";
import { taskMeasure, fmtQty, pctFromQty, qtyOfTotal } from "@/utils/progressMeasure";

const router = useRouter();
const route = useRoute();
const { canCreate, canEditRecord } = usePermissions();
const adapter = createDataAdapter();

const cameFromTaskId = route.query.taskId || null;

const form = reactive({
	projectId: "",
	taskId: cameFromTaskId || "",
	entryDate: localToday(), // the user's today (toISOString is the UTC date)
	progressPct: 0,
	progressQty: 0, // on a task measured in a quantity: the total done so far, in its unit
	narrative: "",
	skilledLabour: 0,
	unskilledLabour: 0,
	weather: "",
	blockerFlag: false,
	blockerNote: "",
});
const ext = useExtensionFields("Task Progress Entry", form);
ext.defaults();
const { errors, applyServerErrors, setErrors, clearError } = useFormErrors({
	task: "taskId",
	entry_date: "entryDate",
	cumulative_progress: "progressPct",
	progress_qty: "progressQty",
	blocker_detail: "blockerNote",
});
const saving = ref(false);

// ----- Attachments -------------------------------------------------------
// Matches the "File progress" modal (opened from a Task): files are picked here
// and held locally until save, then uploaded against the new entry via Frappe's
// native File pipeline (File docs attached_to the Task Progress Entry).
const pendingAttachments = ref([]); // [{ fileName, mime, size, url, file }]
const progressFileInput = ref(null);
// Second input wired with `accept="image/*" capture="environment"` so on mobile
// it opens the rear camera directly; on desktop it falls back to an image picker.
const progressCameraInput = ref(null);

function fmtBytes(n) {
	if (!n) return "0 B";
	if (n < 1024) return `${n} B`;
	if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
	return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}
function openProgressFilePicker() {
	if (progressFileInput.value) progressFileInput.value.click();
}
function openProgressCamera() {
	if (progressCameraInput.value) progressCameraInput.value.click();
}
function onProgressFilesPicked(ev) {
	const files = Array.from(ev.target.files || []);
	for (const f of files) {
		// Camera capture on iOS sometimes gives an empty filename — synthesize one.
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

// Project → its whole sub-tree (self + every nested sub-project). The Task picker
// below is scoped with a `project in [...]` filter, so you can only pick a task
// that belongs to the chosen project or one of its sub-projects.
const allProjectsRes = useDocTypeList("Project", {
	fields: ["name", "parent_project"],
	pageLength: 5000,
	cache: "buildsuite-tpe-project-tree",
});
const projectScope = computed(() => {
	const pid = form.projectId;
	if (!pid) return [];
	const byParent = {};
	for (const p of allProjectsRes.data || []) {
		const parent = p.parent_project;
		if (!byParent[parent]) byParent[parent] = [];
		byParent[parent].push(p.name);
	}
	const out = [];
	const stack = [pid];
	while (stack.length) {
		const cur = stack.pop();
		out.push(cur);
		for (const c of byParent[cur] || []) stack.push(c);
	}
	return out;
});
const taskFilters = computed(() =>
	projectScope.value.length ? [["project", "in", projectScope.value]] : []
);
function onProjectChange() {
	// A task from the previously-selected project no longer applies.
	form.taskId = "";
}

// Load the selected task to show the info banner and pre-fill progress.
const taskResource = ref(null);

function loadTaskResource(taskId) {
	if (!taskId) {
		taskResource.value = null;
		return;
	}
	taskResource.value = adapter.read("Task", taskId, {
		nameField: "name",
		fields: [
			"name",
			"subject",
			"status",
			"progress",
			"project",
			"type",
			"progress_uom",
			"progress_total_qty",
		],
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || "",
				name: row?.subject || row?.name || "",
				status: row?.status || "",
				progress: Number(row?.progress) || 0,
				project: row?.project || "",
				task_type: row?.type || "",
				progressUom: row?.progress_uom || "",
				progressTotalQty: Number(row?.progress_total_qty) || 0,
			}));
		},
	});
}

watch(() => form.taskId, loadTaskResource, { immediate: true });

// Extract the first row from whatever shape the adapter returns — a list
// resource (`.data` array / `{ value: [...] }`) or a document resource (`.doc`).
// Mirrors TaskDetailView's firstResourceRow so progress resolves reliably.
function firstResourceRow(resource) {
	if (resource?.doc) return resource.doc;
	const raw = resource?.data;
	if (Array.isArray(raw)) return raw[0] || null;
	if (Array.isArray(raw?.value)) return raw.value[0] || null;
	if (raw && typeof raw === "object" && "value" in raw) return raw.value || null;
	return raw || null;
}

const selectedTask = computed(() => {
	const row = firstResourceRow(taskResource.value);
	if (!row) return null;
	// Normalise here (not via the adapter transform, which only runs for the
	// list-shaped `.data` path — a `.doc` resource bypasses it).
	return {
		id: row.id || row.name || "",
		name: row.subject || row.name || "",
		status: row.status || "",
		progress: Number(row.progress) || 0,
		project: row.project || "",
		task_type: row.task_type || row.type || "",
		progressUom: row.progressUom || row.progress_uom || "",
		progressTotalQty: Number(row.progressTotalQty ?? row.progress_total_qty) || 0,
	};
});

// How the task's progress is measured (utils/progressMeasure). On a task measured in a quantity
// the entry takes the total done so far in its unit; the server works the percentage out from it.
const measure = computed(() => taskMeasure(selectedTask.value));
// The most any entry on the task records: the floor of a new entry, in the task's unit.
const qtyEntriesResource = ref(null);
watch(
	() => (measure.value.byQty ? selectedTask.value?.id : null),
	(taskId) => {
		qtyEntriesResource.value = taskId
			? adapter.list("Task Progress Entry", {
					fields: ["progress_qty"],
					filters: [["task", "=", taskId]],
					orderBy: "progress_qty desc",
					pageLength: 1,
			  })
			: null;
	},
	{ immediate: true }
);
const qtyFloor = computed(() => {
	if (!measure.value.byQty) return 0;
	if ((Number(selectedTask.value?.progress) || 0) >= 100) return measure.value.total;
	const row = firstResourceRow(qtyEntriesResource.value);
	return Number(row?.progress_qty) || 0;
});
// "Change unit or total on the task" for whoever may edit an Activity task.
const canEditMeasure = computed(
	() => selectedTask.value?.task_type === "Activity" && canEditRecord("task", selectedTask.value)
);
function editTaskMeasure() {
	router.push({ path: `/tasks/${form.taskId}`, query: { edit: 1 } });
}
// What is wrong with the quantity entered, or "" (validate's rules, in the task's unit).
function quantityError() {
	const { uom, total } = measure.value;
	const qty = Number(form.progressQty);
	const now = `${fmtQty(qtyFloor.value)} ${uom}`;
	if (form.progressQty === "" || Number.isNaN(qty) || qty < 0 || qty > total)
		return __("Between 0 and {0} {1}", [fmtQty(total), uom]);
	if (form.blockerFlag)
		return qty < qtyFloor.value
			? __("A blocked day can't lower progress — enter the current {0} or more.", [now])
			: "";
	if (qty <= 0) return __("A progress entry can't be zero — record the quantity actually done.");
	if (qty <= qtyFloor.value)
		return __(
			"Progress must increase — enter more than the current {0}. Entries are cumulative.",
			[now]
		);
	return "";
}
watch(
	() => [form.progressQty, qtyFloor.value, form.blockerFlag, measure.value.byQty],
	() => {
		if (!measure.value.byQty || form.progressQty === "" || form.progressQty === null)
			return clearError("progressQty");
		const msg = quantityError();
		if (msg) errors.value = { ...errors.value, progressQty: msg };
		else clearError("progressQty");
	}
);

// When arriving from a task (route ?taskId=), back-fill the Project picker from
// that task so the picker + the task scope stay consistent.
watch(
	() => selectedTask.value?.project,
	(proj) => {
		if (proj && !form.projectId) form.projectId = proj;
	}
);

// The task's current cumulative progress is the monotonic floor — a new entry
// can never go below it.
const progressFloor = computed(() => Number(selectedTask.value?.progress) || 0);

// Default the entry to the task's current cumulative progress whenever the
// selected task resolves or changes. Mirrors TaskDetailView's openProgress().
watch(
	() => selectedTask.value?.id,
	() => {
		form.progressPct = progressFloor.value;
	}
);
// ...and a quantity entry to the quantity done so far, once it is known.
watch(qtyFloor, (q) => {
	form.progressQty = q;
});

// Live validation — surface the monotonic error the moment the value drops
// below the floor (or out of range), instead of waiting for submit.
watch(
	() => [form.progressPct, progressFloor.value, form.blockerFlag],
	() => {
		if (measure.value.byQty) return; // checked in the unit (quantityError)
		const raw = form.progressPct;
		if (raw === "" || raw === null) {
			clearError("progressPct");
			return;
		}
		const pct = Number(raw);
		if (Number.isNaN(pct) || pct > 100) {
			errors.value = {
				...errors.value,
				progressPct: __("Progress must be between 0 and 100"),
			};
		} else if (form.blockerFlag) {
			// A blocked day may keep the current progress (even 0%), never lower it.
			if (pct < progressFloor.value) {
				errors.value = {
					...errors.value,
					progressPct: __(
						"A blocked day can't lower progress — enter the current {0}% or more.",
						[progressFloor.value]
					),
				};
			} else {
				clearError("progressPct");
			}
		} else if (pct <= 0) {
			errors.value = {
				...errors.value,
				progressPct: __(
					"A progress entry can't be 0% — record the progress actually made."
				),
			};
		} else if (pct <= progressFloor.value) {
			errors.value = {
				...errors.value,
				progressPct: __(
					"Progress must increase — enter a value above the current {0}%. Entries are cumulative.",
					[progressFloor.value]
				),
			};
		} else {
			clearError("progressPct");
		}
	}
);

// Ticking Blocker defaults the entry to the task's current progress (a blocked day
// usually adds none); a value already above it is kept.
watch(
	() => form.blockerFlag,
	(on) => {
		if (measure.value.byQty) {
			const qty = Number(form.progressQty);
			if (on && (form.progressQty === "" || Number.isNaN(qty) || qty < qtyFloor.value))
				form.progressQty = qtyFloor.value;
			return;
		}
		const pct = Number(form.progressPct);
		if (on && (form.progressPct === "" || Number.isNaN(pct) || pct < progressFloor.value))
			form.progressPct = progressFloor.value;
	}
);

// Clamp to the floor on blur/commit so the field can't be left below the task's
// current progress (paste / typing can bypass the input's min attribute).
function clampProgress() {
	if (measure.value.byQty) {
		let qty = Number(form.progressQty);
		if (Number.isNaN(qty)) qty = qtyFloor.value;
		form.progressQty = Math.min(measure.value.total, Math.max(qtyFloor.value, qty));
		return;
	}
	let pct = Number(form.progressPct);
	if (Number.isNaN(pct)) pct = progressFloor.value;
	form.progressPct = Math.min(100, Math.max(progressFloor.value, pct));
}

function validate() {
	const e = {};
	if (!form.projectId) e.projectId = __("Project is required");
	if (!form.taskId) e.taskId = __("Task is required");
	else if (selectedTask.value && Number(selectedTask.value.progress) >= 100)
		e.taskId = __(
			"This task is already Completed — no further progress entries can be added."
		);
	const pct = Number(form.progressPct);
	if (measure.value.byQty) {
		const msg = quantityError();
		if (msg) e.progressQty = msg;
	} else if (Number.isNaN(pct) || pct > 100) {
		e.progressPct = __("Progress must be between 0 and 100");
	} else if (form.blockerFlag) {
		if (pct < progressFloor.value)
			e.progressPct = __(
				"A blocked day can't lower progress — enter the current {0}% or more.",
				[progressFloor.value]
			);
	} else if (pct <= 0) {
		e.progressPct = __("A progress entry can't be 0% — record the progress actually made.");
	} else if (pct <= progressFloor.value) {
		e.progressPct = __(
			"Progress must increase — enter a value above the current {0}%. Entries are cumulative.",
			[progressFloor.value]
		);
	}
	if (form.blockerFlag && !form.blockerNote.trim()) {
		e.blockerNote = __("Describe the blocker");
	}
	setErrors(e);
	return Object.keys(e).length === 0;
}

async function save() {
	if (!validate()) return;
	saving.value = true;
	try {
		const payload = {
			task: form.taskId,
			entry_date: form.entryDate,
			cumulative_progress: measure.value.byQty
				? pctFromQty(form.progressQty, measure.value.total)
				: Number(form.progressPct),
			...(measure.value.byQty ? { progress_qty: Number(form.progressQty) } : {}),
			narrative: form.narrative,
			skilled: Number(form.skilledLabour) || 0,
			unskilled: Number(form.unskilledLabour) || 0,
			weather: form.weather,
			blocker: form.blockerFlag ? 1 : 0,
			blocker_detail: form.blockerNote,
			...ext.payload(), // an installed app's Custom Fields
		};
		await ext.beforeSave(payload, form);
		const created = await adapter.create("Task Progress Entry", payload);
		await ext.afterSave(created, { isNew: true });

		// Upload any pending attachments against the new entry via Frappe's native
		// File pipeline. A failed upload is reported per-file but doesn't unwind the
		// already-filed entry.
		for (const f of pendingAttachments.value) {
			if (!f.file) continue;
			try {
				await new FileUploadHandler().upload(f.file, {
					doctype: "Task Progress Entry",
					docname: created.name || created.id,
					private: true,
				});
			} catch (uploadErr) {
				showToast(__("Filed entry, but failed to attach {0}", [f.fileName]), "error");
				console.error("attachment upload failed:", uploadErr);
			}
		}
		pendingAttachments.value = []; // clear ref without revoking blob URLs

		if (cameFromTaskId) {
			router.push(`/tasks/${cameFromTaskId}`);
		} else {
			router.push(`/progress-entries/${created.name || created.id}`);
		}
	} catch (err) {
		showToast(applyServerErrors(err) ?? __("Failed to file progress entry"), "error");
	} finally {
		saving.value = false;
	}
}
function cancel() {
	router.back();
}

const WEATHER_OPTIONS = ["Clear", "Rainy", "Hot", "Cold", "Storm"];

const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Task Progress Entry"), to: "/progress-entries" },
	{ label: __("New") },
];
</script>

<template>
	<DeskPage
		:title="__('New Progress Entry')"
		:subtitle="__('File today\'s progress against a task — labour, weather, blockers')"
		:breadcrumbs="breadcrumbs"
	>
		<div
			v-if="!canCreate('taskProgressEntry')"
			class="px-3 py-2 bg-warning-50 border border-warning-100 text-xs text-warning-700 dark:bg-ink-800 dark:border-ink-700"
			style="border-radius: 6px"
		>
			{{ __("You don't have permission to file a progress entry.") }}
		</div>
		<DeskForm v-else>
			<template #action-bar>
				<DeskActionBar
					:save-label="saving ? __('Filing…') : __('File entry')"
					:saving="saving"
					@save="save"
					@cancel="cancel"
				/>
			</template>

			<div class="max-w-3xl mx-auto">
				<ExtensionSlot :name="ext.slot('top')" :context="ext.context" />
				<DeskSection id="project-task-date" :title="__('Project, task & date')" :cols="2">
					<DeskField
						name="project_id"
						:label="__('Project')"
						required
						:error="errors.projectId"
					>
						<DeskLinkPicker
							v-model="form.projectId"
							doctype="Project"
							label-field="project_name"
							value-field="name"
							:search-fields="['project_name', 'custom_project_id', 'name']"
							:page-length="20"
							:placeholder="__('— Select project —')"
							@change="onProjectChange"
						/>
					</DeskField>
					<DeskField name="task_id" :label="__('Task')" required :error="errors.taskId">
						<DeskLinkPicker
							v-model="form.taskId"
							doctype="Task"
							label-field="subject"
							value-field="name"
							:search-fields="['subject', 'name']"
							:filters="taskFilters"
							:disabled="!form.projectId"
							:page-length="20"
							:placeholder="
								form.projectId
									? __('— Select task —')
									: __('— Select a project first —')
							"
						/>
					</DeskField>
					<DeskField name="entry_date" :label="__('Entry date')">
						<DeskInput v-model="form.entryDate" type="date" />
					</DeskField>
					<div
						v-if="selectedTask"
						class="md:col-span-2 text-xs text-ink-500 bg-ink-50 border border-ink-200 px-3 py-2"
						style="border-radius: 2px"
					>
						{{ __("Selected task") }}
						<strong class="text-ink-800">{{ selectedTask.name }}</strong>
						{{ __("is currently at") }}
						<strong class="text-ink-800 tabular-nums"
							>{{
								measure.byQty
									? qtyOfTotal(qtyFloor, measure)
									: `${selectedTask.progress}%`
							}}
							· {{ selectedTask.status }}</strong
						>{{
							__(
								". The cumulative progress you enter below will become the task's new state on save."
							)
						}}
					</div>
				</DeskSection>

				<DeskSection id="progress" :title="__('Progress')" :cols="2">
					<div class="md:col-span-2" @focusout="clampProgress">
						<ProgressDoneField
							v-model:pct="form.progressPct"
							v-model:qty="form.progressQty"
							:measure="measure"
							:min-pct="progressFloor"
							:can-edit-on-task="canEditMeasure"
							:errors="errors"
							@edit-task="editTaskMeasure"
						/>
					</div>
					<div class="md:col-span-2">
						<DeskField
							name="narrative"
							:label="__('Narrative')"
							:hint="__('What was completed today? Any context worth recording?')"
						>
							<DeskTextarea
								v-model="form.narrative"
								:rows="3"
								:placeholder="
									__(
										'e.g. Bays 3-4 complete; 285 of 380 m² done. Cube test taken.'
									)
								"
							/>
						</DeskField>
					</div>
				</DeskSection>

				<DeskSection
					id="labour-deployed-today"
					:title="__('Labour deployed today')"
					:cols="2"
				>
					<DeskField
						name="skilled_labour"
						:label="__('Skilled labour')"
						:hint="__('Count of skilled workers on site today')"
					>
						<DeskInput v-model="form.skilledLabour" type="number" />
					</DeskField>
					<DeskField
						name="unskilled_labour"
						:label="__('Unskilled labour')"
						:hint="__('Count of unskilled workers / helpers')"
					>
						<DeskInput v-model="form.unskilledLabour" type="number" />
					</DeskField>
				</DeskSection>

				<DeskSection id="site-conditions" :title="__('Site conditions')" :cols="2">
					<DeskField
						name="weather"
						:label="__('Weather')"
						:hint="__('Optional · only if it\'s worth recording')"
					>
						<DeskSelect v-model="form.weather">
							<option value="">{{ __("— No record —") }}</option>
							<option v-for="w in WEATHER_OPTIONS" :key="w" :value="w">
								{{ __(w) }}
							</option>
						</DeskSelect>
					</DeskField>
					<DeskField name="blocker_flag" :label="__('Blocker')">
						<label
							class="flex items-center gap-2 py-1 text-sm text-ink-700 cursor-pointer"
						>
							<input
								v-model="form.blockerFlag"
								type="checkbox"
								class="h-3.5 w-3.5"
							/>
							{{ __("Flag a blocker on this entry") }}
						</label>
					</DeskField>
					<div v-if="form.blockerFlag" class="md:col-span-2">
						<DeskField
							name="blocker_note"
							:label="__('Blocker detail')"
							required
							:hint="__('What blocked progress today?')"
							:error="errors.blockerNote"
						>
							<DeskTextarea
								v-model="form.blockerNote"
								:rows="2"
								:placeholder="
									__('e.g. Afternoon shower delayed final bay by 2 hours')
								"
							/>
						</DeskField>
					</div>
				</DeskSection>

				<DeskSection id="attachments" :title="__('Attachments')" :cols="1">
					<input
						ref="progressFileInput"
						type="file"
						multiple
						class="hidden"
						@change="onProgressFilesPicked"
					/>
					<input
						ref="progressCameraInput"
						type="file"
						accept="image/*"
						capture="environment"
						class="hidden"
						@change="onProgressFilesPicked"
					/>
					<DeskField
						name="files"
						:label="__('Files')"
						:hint="
							__(
								'Site photos, QC reports, drawings — picked here and saved with the entry.'
							)
						"
					>
						<div class="space-y-2 py-1">
							<ul v-if="pendingAttachments.length" class="space-y-1.5">
								<li
									v-for="(att, idx) in pendingAttachments"
									:key="idx"
									class="flex items-center gap-2 px-2.5 py-1.5 bg-ink-50 border border-ink-200 text-xs"
									style="border-radius: 6px"
								>
									<img
										v-if="att.mime?.startsWith('image/') && att.url"
										:src="att.url"
										class="w-8 h-8 object-cover flex-shrink-0"
										style="border-radius: 4px"
										alt=""
									/>
									<svg
										v-else
										class="w-4 h-4 text-ink-500"
										viewBox="0 0 24 24"
										fill="none"
										stroke="currentColor"
										stroke-width="1.8"
										stroke-linecap="round"
										stroke-linejoin="round"
										aria-hidden="true"
										v-html="getWorkspaceIconPath('paperclip')"
									/>
									<span class="flex-1 min-w-0 truncate text-ink-800">{{
										att.fileName
									}}</span>
									<span class="text-[11px] text-ink-500 tabular-nums">{{
										fmtBytes(att.size)
									}}</span>
									<button
										type="button"
										class="text-ink-400 hover:text-danger-700 text-base leading-none"
										:aria-label="__('Remove')"
										@click="removePendingAttachment(idx)"
									>
										×
									</button>
								</li>
							</ul>
							<div class="flex items-center gap-2 flex-wrap">
								<button
									type="button"
									class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 inline-flex items-center gap-1"
									style="border-radius: 6px"
									@click="openProgressFilePicker"
								>
									<span class="text-sm leading-none">+</span>
									<span>{{
										pendingAttachments.length
											? __("Attach files")
											: __("Attach file")
									}}</span>
								</button>
								<button
									type="button"
									class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 inline-flex items-center gap-1.5"
									style="border-radius: 6px"
									@click="openProgressCamera"
								>
									<svg
										class="w-3.5 h-3.5"
										viewBox="0 0 24 24"
										fill="none"
										stroke="currentColor"
										stroke-width="1.8"
										stroke-linecap="round"
										stroke-linejoin="round"
										aria-hidden="true"
										v-html="getWorkspaceIconPath('camera')"
									/>
									<span>{{ __("Capture photo") }}</span>
								</button>
							</div>
						</div>
					</DeskField>
				</DeskSection>
			</div>
			<ExtensionSlot :name="ext.slot('bottom')" :context="ext.context" />
		</DeskForm>
	</DeskPage>
</template>

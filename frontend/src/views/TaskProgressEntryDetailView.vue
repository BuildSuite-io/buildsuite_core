<script setup>
import { usePageTitle } from "@/composables/usePageTitle";
import { ref, computed, watch, nextTick } from "vue";
import { useRouter } from "vue-router";
import { createDataAdapter } from "@/data/adapters";
import { usePermissions } from "@/composables/usePermissions";
import { showToast } from "@/utils/appToast";
import { useUserNames } from "@/composables/useUserNames";
import { __ } from "@/utils/translate";
import { taskMeasure, fmtQty, qtyOfTotal } from "@/utils/progressMeasure";
import { parseFrappeError, isPermissionDenied } from "@/utils/frappeError";
import AccessDenied from "@/components/AccessDenied.vue";
import { toDateInputValue } from "@/utils/dateInput";
import UserAvatar from "@/components/UserAvatar.vue";
import ConfirmDialog from "@/components/ConfirmDialog.vue";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import FileUploadHandler from "frappe-ui-file-upload-handler";
import { fmtDate } from "@/utils/format";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";

// Users show by full name, never by their email id.
const { userName } = useUserNames();

const props = defineProps({ id: String });
const router = useRouter();
const adapter = createDataAdapter();

function firstResourceRow(resource) {
	if (resource?.doc) return resource.doc;
	const raw = resource?.data;
	if (Array.isArray(raw)) return raw[0] || null;
	if (Array.isArray(raw?.value)) return raw.value[0] || null;
	if (raw && typeof raw === "object" && "value" in raw) return raw.value || null;
	return raw || null;
}

// ── Entry ────────────────────────────────────────────────────────────────────

const entryResource = ref(null);
const accessDenied = computed(() => isPermissionDenied(entryResource.value?.error));

function loadEntryResource() {
	if (!props.id) {
		entryResource.value = null;
		return;
	}
	entryResource.value = adapter.read("Task Progress Entry", props.id, {
		nameField: "name",
		fields: [
			"name",
			"task",
			"entry_date",
			"cumulative_progress",
			"progress_qty",
			"skilled",
			"unskilled",
			"weather",
			"blocker",
			"blocker_detail",
			"narrative",
			"owner",
			"creation",
		],
		cache: `buildsuite-task-update-detail:${props.id}`,
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || "",
				task: row?.task || "",
				entryDate: row?.entry_date || null,
				progressPct: Number(row?.cumulative_progress) || 0,
				progressQty: Number(row?.progress_qty) || 0,
				narrative: row?.narrative || "",
				skilledLabour: Number(row?.skilled) || 0,
				unskilledLabour: Number(row?.unskilled) || 0,
				weather: row?.weather || "",
				blockerFlag: !!Number(row?.blocker),
				blockerNote: row?.blocker_detail || "",
				enteredBy: row?.owner || "",
				owner: row?.owner || "",
				createdAt: row?.creation || null,
			}));
		},
	});
}

watch(() => props.id, loadEntryResource, { immediate: true });

const entry = computed(() => firstResourceRow(entryResource.value));

// Permission gates (matrix-driven; own-scope resolves against the entry's owner).
const { canEditRecord, canDeleteRecord } = usePermissions();
const canEditEntry = computed(() => canEditRecord("taskProgressEntry", entry.value));
const canDeleteEntry = computed(() => canDeleteRecord("taskProgressEntry", entry.value));

// ── Related records ──────────────────────────────────────────────────────────

const taskResource = ref(null);

function loadTaskResource(taskId) {
	if (!taskId) {
		taskResource.value = null;
		return;
	}
	taskResource.value = adapter.read("Task", taskId, {
		fields: [
			"name",
			"subject",
			"project",
			"work_package",
			"status",
			"progress",
			"progress_uom",
			"progress_total_qty",
		],
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || "",
				name: row?.subject || row?.name || "",
				projectId: row?.project || "",
				workPackageId: row?.work_package || "",
				status: row?.status || "",
				progress: Number(row?.progress) || 0,
				progressUom: row?.progress_uom || "",
				progressTotalQty: Number(row?.progress_total_qty) || 0,
			}));
		},
	});
}

watch(() => entry.value?.task, loadTaskResource, { immediate: true });
const task = computed(() => firstResourceRow(taskResource.value));
// A task measured in a quantity shows and edits the entry in its unit (utils/progressMeasure).
const measure = computed(() => taskMeasure(task.value));

const projectResource = ref(null);

function loadProjectResource(projectId) {
	if (!projectId) {
		projectResource.value = null;
		return;
	}
	projectResource.value = adapter.read("Project", projectId, {
		fields: ["name", "project_name"],
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || "",
				name: row?.project_name || row?.name || "",
			}));
		},
	});
}

watch(() => task.value?.projectId, loadProjectResource, { immediate: true });
const project = computed(() => firstResourceRow(projectResource.value));

const wpResource = ref(null);

function loadWpResource(wpId) {
	if (!wpId) {
		wpResource.value = null;
		return;
	}
	wpResource.value = adapter.read("Work Package", wpId, {
		fields: ["name", "work_package_name"],
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || "",
				name: row?.work_package_name || row?.name || "",
			}));
		},
	});
}

watch(() => task.value?.workPackageId, loadWpResource, { immediate: true });
const wp = computed(() => firstResourceRow(wpResource.value));

// ── Latest-on-task check ─────────────────────────────────────────────────────

const latestEntriesResource = ref(null);

function loadLatestEntriesResource(taskId) {
	if (!taskId) {
		latestEntriesResource.value = null;
		return;
	}
	latestEntriesResource.value = adapter.list("Task Progress Entry", {
		filters: [["task", "=", taskId]],
		fields: ["name", "entry_date", "cumulative_progress"],
		orderBy: "entry_date desc",
		pageLength: 1,
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || "",
				entryDate: row?.entry_date || null,
				progressPct: Number(row?.cumulative_progress) || 0,
			}));
		},
	});
}

watch(() => task.value?.id, loadLatestEntriesResource, { immediate: true });

const latestOnTask = computed(() => {
	const raw = latestEntriesResource.value?.data;
	if (Array.isArray(raw)) return raw[0] || null;
	if (Array.isArray(raw?.value)) return raw.value[0] || null;
	return null;
});
const isLatestOnTask = computed(
	() => latestOnTask.value && entry.value && latestOnTask.value.id === entry.value.id
);

// ── Edit form ────────────────────────────────────────────────────────────────

const editing = ref(false);
const saving = ref(false);
const form = ref({});

function buildEntryForm(source) {
	if (!source) return {};
	return {
		entryDate: toDateInputValue(source.entryDate),
		progressPct: source.progressPct ?? 0,
		progressQty: source.progressQty ?? 0,
		narrative: source.narrative || "",
		skilledLabour: source.skilledLabour ?? 0,
		unskilledLabour: source.unskilledLabour ?? 0,
		weather: source.weather || "",
		blockerFlag: !!source.blockerFlag,
		blockerNote: source.blockerNote || "",
	};
}

watch(
	entry,
	(e) => {
		if (e && !editing.value) form.value = buildEntryForm(e);
	},
	{ immediate: true }
);

function startEdit() {
	if (entry.value) form.value = buildEntryForm(entry.value);
	editing.value = true;
}

async function saveEdit() {
	const o = buildEntryForm(entry.value);
	const f = form.value;
	// No-op guard — if nothing changed, don't hit the server or create a log.
	const unchanged =
		o.entryDate === f.entryDate &&
		Number(o.progressPct) === Number(f.progressPct) &&
		Number(o.progressQty) === Number(f.progressQty) &&
		(o.narrative || "") === (f.narrative || "") &&
		Number(o.skilledLabour) === Number(f.skilledLabour) &&
		Number(o.unskilledLabour) === Number(f.unskilledLabour) &&
		(o.weather || "") === (f.weather || "") &&
		!!o.blockerFlag === !!f.blockerFlag &&
		(o.blockerNote || "") === (f.blockerNote || "");
	if (unchanged) {
		showToast(__("No changes made"));
		editing.value = false;
		return;
	}
	// Monotonic — progress entries are cumulative; this entry can't be edited below
	// its recorded value (decrementing is not supported; the backend also rejects it).
	const byQty = measure.value.byQty;
	const qtyFloor = Number(o.progressQty) || 0;
	if (byQty && !(Number(f.progressQty) <= measure.value.total)) {
		showToast(
			__("Between 0 and {0} {1}", [fmtQty(measure.value.total), measure.value.uom]),
			"error"
		);
		return;
	}
	if (byQty && Number(f.progressQty) < qtyFloor) {
		showToast(
			__("Progress can't go below the recorded {0}. Entries are cumulative.", [
				`${fmtQty(qtyFloor)} ${measure.value.uom}`,
			]),
			"error"
		);
		return;
	}
	const floor = Number(o.progressPct) || 0;
	if (!byQty && Number(f.progressPct) < floor) {
		showToast(
			__("Progress can't go below the recorded {0}%. Entries are cumulative.", [floor]),
			"error"
		);
		return;
	}
	saving.value = true;
	try {
		await adapter.update("Task Progress Entry", props.id, {
			entry_date: form.value.entryDate,
			cumulative_progress: Number(form.value.progressPct),
			// the quantity done, on a task measured in one: the server works the % out from it
			...(byQty ? { progress_qty: Number(form.value.progressQty) } : {}),
			narrative: form.value.narrative,
			skilled: Number(form.value.skilledLabour) || 0,
			unskilled: Number(form.value.unskilledLabour) || 0,
			weather: form.value.weather,
			blocker: form.value.blockerFlag ? 1 : 0,
			blocker_detail: form.value.blockerNote,
		});
		editing.value = false;
		entryResource.value?.reload?.();
		showToast(__("Progress entry updated"));
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to save progress entry"), "error");
	} finally {
		saving.value = false;
	}
}

function cancelEdit() {
	if (entry.value) form.value = buildEntryForm(entry.value);
	editing.value = false;
}

function onPrimary() {
	if (editing.value) saveEdit();
	else startEdit();
}

// ── Delete ───────────────────────────────────────────────────────────────────

const showDeleteConfirm = ref(false);
const deleteLoading = ref(false);

function deleteEntry() {
	showDeleteConfirm.value = true;
}

async function confirmDelete() {
	deleteLoading.value = true;
	const taskId = entry.value?.task;
	try {
		await adapter.remove("Task Progress Entry", props.id);
		showDeleteConfirm.value = false;
		await router.push(taskId ? `/tasks/${taskId}` : "/progress-entries");
		await nextTick();
		showToast(__("Progress entry deleted"));
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to delete progress entry"), "error");
	} finally {
		deleteLoading.value = false;
	}
}

// ── Attachments ──────────────────────────────────────────────────────────────

const attachmentsResource = ref(null);
const uploadingCount = ref(0);
const attachFileInput = ref(null);

function loadAttachmentsResource(entryId) {
	if (!entryId) {
		attachmentsResource.value = null;
		return;
	}
	attachmentsResource.value = adapter.list("File", {
		filters: [
			["attached_to_doctype", "=", "Task Progress Entry"],
			["attached_to_name", "=", entryId],
		],
		fields: ["name", "file_name", "file_url", "file_size", "is_private", "creation", "owner"],
		orderBy: "creation desc",
	});
}

watch(() => entry.value?.id, loadAttachmentsResource, { immediate: true });

const attachedFiles = computed(() => {
	const raw = attachmentsResource.value?.data;
	if (Array.isArray(raw)) return raw;
	if (Array.isArray(raw?.value)) return raw.value;
	return [];
});

async function onAttachFilesPicked(e) {
	const files = Array.from(e.target.files || []);
	if (!files.length) return;
	uploadingCount.value += files.length;
	for (const file of files) {
		const handler = new FileUploadHandler();
		try {
			await handler.upload(file, {
				doctype: "Task Progress Entry",
				docname: props.id,
				private: true,
			});
		} catch (err) {
			showToast(__("Failed to upload {0}", [file.name]), "error");
			console.error("upload failed:", err);
		} finally {
			uploadingCount.value--;
		}
	}
	attachmentsResource.value?.reload?.();
	if (e.target) e.target.value = "";
}

const showFileDeleteConfirm = ref(false);
const fileDeleteLoading = ref(false);
const pendingFileDelete = ref(null);

function deleteFile(fileId, fileName) {
	pendingFileDelete.value = { id: fileId, name: fileName };
	showFileDeleteConfirm.value = true;
}

async function confirmFileDelete() {
	if (!pendingFileDelete.value) return;
	fileDeleteLoading.value = true;
	try {
		await adapter.remove("File", pendingFileDelete.value.id);
		showFileDeleteConfirm.value = false;
		pendingFileDelete.value = null;
		attachmentsResource.value?.reload?.();
		showToast(__("Attachment deleted"));
	} catch (err) {
		showToast(__("Failed to delete attachment"), "error");
		console.error("deleteFile failed:", err);
	} finally {
		fileDeleteLoading.value = false;
	}
}

function fileIcon(url) {
	const ext = (url || "").split(".").pop().toLowerCase();
	if (["jpg", "jpeg", "png", "gif", "webp", "svg"].includes(ext)) return "image";
	if (ext === "pdf") return "file-text";
	if (["dwg", "dxf"].includes(ext)) return "estimation";
	if (["doc", "docx"].includes(ext)) return "file-text";
	if (["xls", "xlsx", "csv"].includes(ext)) return "chart-line";
	if (["zip", "rar", "7z"].includes(ext)) return "archive";
	return "file";
}

function formatFileSize(bytes) {
	if (!bytes) return "0 B";
	const units = ["B", "KB", "MB", "GB"];
	let i = 0,
		n = bytes;
	while (n >= 1024 && i < units.length - 1) {
		n /= 1024;
		i++;
	}
	return (i === 0 ? n : n.toFixed(n < 10 ? 1 : 0)) + " " + units[i];
}

// ── Display helpers ──────────────────────────────────────────────────────────

const WEATHER_OPTIONS = ["Clear", "Rainy", "Hot", "Cold", "Storm"];
const WEATHER_ICON = { Clear: "☀️", Rainy: "🌧️", Hot: "🌡️", Cold: "❄️", Storm: "⛈️" };

const deleteMessage = computed(() =>
	isLatestOnTask.value
		? __(
				"Delete this entry? It's the latest on the task — the task's progress will revert to the previous entry (or 0% if this is the only one)."
		  )
		: __(
				"Delete this entry? It's a historical entry; the task's current progress will not change."
		  )
);

const breadcrumbs = computed(() => {
	const out = [
		{ label: __("BuildSuite Core"), to: "/" },
		{ label: __("Task Progress Entry"), to: "/progress-entries" },
	];
	if (task.value) out.push({ label: task.value.name, to: `/tasks/${task.value.id}` });
	return out;
});

const titleStatuses = computed(() => {
	if (!entry.value) return [];
	const out = [
		measure.value.byQty
			? `${fmtQty(entry.value.progressQty)} ${measure.value.uom} (${
					entry.value.progressPct
			  }%)`
			: __("{0}% cumulative", [entry.value.progressPct]),
	];
	if (entry.value.blockerFlag) out.push(__("Blocker"));
	if (isLatestOnTask.value) out.push(__("Latest on task"));
	return out;
});

const subtitle = computed(() =>
	entry.value ? `${entry.value.id} · ${fmtDate(entry.value.entryDate)}` : ""
);

usePageTitle(() => task.value?.name || entry.value?.id);
</script>

<template>
	<DeskPage
		v-if="entry"
		:title="task ? task.name : entry.id"
		:subtitle="subtitle"
		:breadcrumbs="breadcrumbs"
		:status="titleStatuses"
	>
		<DeskForm>
			<template #action-bar>
				<DeskActionBar
					:save-label="editing ? (saving ? __('Saving…') : __('Save')) : __('Edit')"
					:show-save="canEditEntry"
					:show-cancel="editing"
					:cancel-label="__('Cancel')"
					@save="onPrimary"
					@cancel="cancelEdit"
				>
					<template #left>
						<span
							v-if="!isLatestOnTask && latestOnTask"
							class="text-[11px] text-ink-500"
						>
							{{ __("⚠ Older entry — task's current progress is") }}
							<DeskLink
								:to="`/progress-entries/${latestOnTask.id}`"
								class="font-medium"
							>
								{{ latestOnTask.progressPct }}% ({{ latestOnTask.id }})
							</DeskLink>
						</span>
					</template>
					<template #menu>
						<button
							v-if="canDeleteEntry"
							type="button"
							class="text-xs px-2 py-1 border border-ink-200 bg-white hover:bg-ink-50"
							style="border-radius: 2px; color: #b91c1c"
							@click="deleteEntry"
						>
							{{ __("Delete") }}
						</button>
					</template>
				</DeskActionBar>
			</template>

			<!-- 2-col body: main details left, Connections right -->
			<div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
				<div class="lg:col-span-2">
					<!-- Progress section — view mode -->
					<DeskSection id="progress" v-if="!editing" :title="__('Progress')">
						<DeskField :label="__('Entry date')">
							<div class="text-sm text-ink-900 py-1">
								{{ fmtDate(entry.entryDate) }}
							</div>
						</DeskField>
						<DeskField :label="__('Cumulative progress')">
							<div class="flex items-center gap-3 py-1">
								<div
									class="flex-1 h-1.5 bg-ink-100 overflow-hidden"
									style="border-radius: 2px"
								>
									<div
										class="h-full"
										:class="
											entry.progressPct === 100
												? 'bg-success-500'
												: entry.progressPct > 0
												? 'bg-brand-500'
												: 'bg-ink-300'
										"
										:style="`width:${entry.progressPct}%`"
									></div>
								</div>
								<span
									class="text-base font-semibold tabular-nums text-ink-900 w-12 text-end"
									>{{ entry.progressPct }}%</span
								>
							</div>
							<div
								v-if="measure.byQty"
								data-test="tpe-detail-qty"
								class="text-sm text-ink-700 tabular-nums"
							>
								{{ qtyOfTotal(entry.progressQty, measure) }}
							</div>
						</DeskField>
						<DeskField :label="__('Narrative')">
							<div class="text-sm text-ink-700 py-1 whitespace-pre-wrap">
								{{ entry.narrative || "—" }}
							</div>
						</DeskField>
					</DeskSection>

					<!-- Progress section — edit mode -->
					<DeskSection id="progress-2" v-else :title="__('Progress')">
						<DeskField :label="__('Entry date')">
							<DeskInput v-model="form.entryDate" type="date" />
						</DeskField>
						<DeskField
							v-if="measure.byQty"
							:label="__('Cumulative quantity done ({0})', [measure.uom])"
							required
							:hint="
								__('Out of {0} {1}. The percent follows from it.', [
									fmtQty(measure.total),
									measure.uom,
								])
							"
						>
							<DeskInput
								v-model="form.progressQty"
								type="number"
								min="0"
								:max="measure.total"
								step="any"
							/>
						</DeskField>
						<DeskField
							v-else
							:label="__('Cumulative progress (%)')"
							required
							:hint="
								__('The NEW cumulative % after this entry — not a delta. 0–100.')
							"
						>
							<DeskInput
								v-model="form.progressPct"
								type="number"
								min="0"
								max="100"
								step="1"
							/>
						</DeskField>
						<DeskField :label="__('Narrative')">
							<DeskTextarea
								v-model="form.narrative"
								:rows="3"
								:placeholder="
									__('What was completed today? Any context worth recording?')
								"
							/>
						</DeskField>
					</DeskSection>

					<!-- Labour section — view mode -->
					<DeskSection
						id="labour-deployed-today"
						v-if="!editing"
						:title="__('Labour deployed today')"
						:cols="2"
					>
						<DeskField :label="__('Skilled labour')">
							<div class="text-sm text-ink-900 py-1 tabular-nums">
								{{ entry.skilledLabour || 0 }}
							</div>
						</DeskField>
						<DeskField :label="__('Unskilled labour')">
							<div class="text-sm text-ink-900 py-1 tabular-nums">
								{{ entry.unskilledLabour || 0 }}
							</div>
						</DeskField>
					</DeskSection>

					<!-- Labour section — edit mode -->
					<DeskSection
						id="labour-deployed-today-2"
						v-else
						:title="__('Labour deployed today')"
						:cols="2"
					>
						<DeskField
							:label="__('Skilled labour')"
							:hint="__('Count of skilled workers on site today')"
						>
							<DeskInput v-model="form.skilledLabour" type="number" />
						</DeskField>
						<DeskField
							:label="__('Unskilled labour')"
							:hint="__('Count of unskilled workers / helpers')"
						>
							<DeskInput v-model="form.unskilledLabour" type="number" />
						</DeskField>
					</DeskSection>

					<!-- Site conditions — view mode -->
					<DeskSection
						id="site-conditions"
						v-if="!editing"
						:title="__('Site conditions')"
						:cols="2"
					>
						<DeskField :label="__('Weather')">
							<div class="text-sm text-ink-900 py-1">
								<span v-if="entry.weather">
									<span class="me-1">{{
										WEATHER_ICON[entry.weather] || ""
									}}</span
									>{{ __(entry.weather) }}
								</span>
								<span v-else class="text-ink-400">—</span>
							</div>
						</DeskField>
						<DeskField :label="__('Blocker')">
							<div class="text-sm py-1">
								<span
									v-if="entry.blockerFlag"
									class="text-[10px] px-1.5 py-0.5 bg-danger-50 text-danger-700 font-medium"
									style="border-radius: 2px"
									>{{ __("🚩 Blocker flagged") }}</span
								>
								<span v-else class="text-ink-500 text-xs">{{
									__("No blocker")
								}}</span>
							</div>
						</DeskField>
						<div v-if="entry.blockerFlag && entry.blockerNote" class="md:col-span-2">
							<DeskField :label="__('Blocker detail')">
								<div class="text-sm text-ink-700 py-1 whitespace-pre-wrap">
									{{ entry.blockerNote }}
								</div>
							</DeskField>
						</div>
					</DeskSection>

					<!-- Site conditions — edit mode -->
					<DeskSection
						id="site-conditions-2"
						v-else
						:title="__('Site conditions')"
						:cols="2"
					>
						<DeskField :label="__('Weather')">
							<DeskSelect v-model="form.weather">
								<option value="">{{ __("— No record —") }}</option>
								<option v-for="w in WEATHER_OPTIONS" :key="w" :value="w">
									{{ __(w) }}
								</option>
							</DeskSelect>
						</DeskField>
						<DeskField :label="__('Blocker')">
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
								:label="__('Blocker detail')"
								:hint="__('What blocked progress today?')"
							>
								<DeskTextarea v-model="form.blockerNote" :rows="2" />
							</DeskField>
						</div>
					</DeskSection>

					<!-- Attachments -->
					<DeskSection id="attachments" :title="__('Attachments')">
						<div class="md:col-span-2">
							<div
								v-if="attachedFiles.length"
								class="bg-white border border-ink-200 mb-3"
								style="border-radius: 6px"
							>
								<div
									class="grid bg-ink-50 border-b border-ink-200 text-[10px] uppercase tracking-wider text-ink-500 font-medium"
									style="grid-template-columns: 24px 1fr 70px 32px"
								>
									<div></div>
									<div class="px-3 py-1.5">{{ __("File") }}</div>
									<div class="px-3 py-1.5 text-end">{{ __("Size") }}</div>
									<div></div>
								</div>
								<div
									v-for="f in attachedFiles"
									:key="f.name"
									class="grid hover:bg-brand-50 border-b border-ink-100 last:border-b-0 items-center"
									style="grid-template-columns: 24px 1fr 70px 32px"
								>
									<div class="px-1 py-2 text-center">
										<svg
											class="w-3.5 h-3.5 text-ink-400 mx-auto"
											viewBox="0 0 24 24"
											fill="none"
											stroke="currentColor"
											stroke-width="1.8"
											stroke-linecap="round"
											stroke-linejoin="round"
											v-html="getWorkspaceIconPath(fileIcon(f.file_url))"
										/>
									</div>
									<div class="px-3 py-2 min-w-0">
										<a
											:href="f.file_url"
											target="_blank"
											rel="noopener"
											class="text-xs text-brand-700 hover:underline truncate block"
											>{{ f.file_name }}</a
										>
									</div>
									<div
										class="px-3 py-2 text-end text-xs text-ink-500 tabular-nums"
									>
										{{ formatFileSize(f.file_size) }}
									</div>
									<div class="px-1 py-2 flex justify-center">
										<button
											v-if="canEditEntry"
											type="button"
											class="text-xs px-1 py-0.5 border border-ink-200 bg-white hover:bg-danger-50 text-danger-700"
											style="border-radius: 4px"
											@click="deleteFile(f.name, f.file_name)"
										>
											✕
										</button>
									</div>
								</div>
							</div>

							<input
								ref="attachFileInput"
								type="file"
								multiple
								class="hidden"
								@change="onAttachFilesPicked"
							/>
							<button
								v-if="canEditEntry"
								type="button"
								class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
								style="border-radius: 6px"
								:disabled="uploadingCount > 0"
								@click="attachFileInput?.click()"
							>
								{{
									uploadingCount > 0
										? __("Uploading… ({0})", [uploadingCount])
										: __("+ Attach file")
								}}
							</button>
						</div>
					</DeskSection>
				</div>

				<!-- Connections panel -->
				<aside class="lg:col-span-1 space-y-2">
					<div
						class="bg-white border border-ink-200 px-3 py-2"
						style="border-radius: 2px"
					>
						<div
							class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>
							{{ __("Task") }}
						</div>
						<DeskLink
							v-if="task"
							:to="`/tasks/${task.id}`"
							class="text-sm font-medium"
							>{{ task.name }}</DeskLink
						>
						<span v-else class="text-sm text-ink-500">—</span>
						<div v-if="task" class="text-[11px] text-ink-500 mt-1">
							{{ __("Currently") }} {{ task.progress }}% · {{ __(task.status) }}
						</div>
					</div>
					<div
						v-if="project"
						class="bg-white border border-ink-200 px-3 py-2"
						style="border-radius: 2px"
					>
						<div
							class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>
							{{ __("Project") }}
						</div>
						<DeskLink :to="`/projects/${project.id}`" class="text-sm font-medium">{{
							project.name
						}}</DeskLink>
					</div>
					<div
						v-if="wp"
						class="bg-white border border-ink-200 px-3 py-2"
						style="border-radius: 2px"
					>
						<div
							class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>
							{{ __("Work Package") }}
						</div>
						<DeskLink :to="`/work-packages/${wp.id}`" class="text-sm font-medium">{{
							wp.name
						}}</DeskLink>
					</div>
					<div
						class="bg-white border border-ink-200 px-3 py-2"
						style="border-radius: 2px"
					>
						<div
							class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>
							{{ __("Entered by") }}
						</div>
						<div class="inline-flex items-center gap-2">
							<UserAvatar :user-id="entry.enteredBy" />
							<span class="text-sm text-ink-700">{{
								userName(entry.enteredBy) || "—"
							}}</span>
						</div>
					</div>
					<div
						class="bg-white border border-ink-200 px-3 py-2"
						style="border-radius: 2px"
					>
						<div
							class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>
							{{ __("Total labour") }}
						</div>
						<div class="text-sm text-ink-700 tabular-nums">
							{{
								__("{0} workers", [
									(entry.skilledLabour || 0) + (entry.unskilledLabour || 0),
								])
							}}
							<span class="text-[11px] text-ink-500">{{
								__("({0} skilled, {1} unskilled)", [
									entry.skilledLabour || 0,
									entry.unskilledLabour || 0,
								])
							}}</span>
						</div>
					</div>
				</aside>
			</div>
		</DeskForm>

		<ConfirmDialog
			v-model:open="showDeleteConfirm"
			:title="__('Delete progress entry')"
			:message="deleteMessage"
			:confirm-label="__('Delete')"
			:destructive="true"
			:loading="deleteLoading"
			@confirm="confirmDelete"
		/>

		<ConfirmDialog
			v-model:open="showFileDeleteConfirm"
			:title="__('Delete attachment')"
			:message="
				pendingFileDelete
					? __('Delete \'{0}\'? This cannot be undone.', [pendingFileDelete.name])
					: ''
			"
			:confirm-label="__('Delete')"
			:destructive="true"
			:loading="fileDeleteLoading"
			@confirm="confirmFileDelete"
		/>
	</DeskPage>

	<AccessDenied
		v-else-if="accessDenied"
		:title="__('You don\'t have access to this progress entry')"
		back-to="/progress-entries"
		:back-label="__('Back to Progress Entries')"
	/>

	<div v-else class="px-6 py-20 text-center text-sm text-ink-400">
		{{ __("Progress entry not found.") }}
	</div>
</template>

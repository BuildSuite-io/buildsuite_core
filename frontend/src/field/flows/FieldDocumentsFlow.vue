<script setup>
// /p/:projectId/documents (prototype SiteDocumentsFlow, S231/S493): the project's documents as the
// full app shows them (the project's Attachments tab and each task's files), one folder at a time:
//   Attachments                  the Task files folder, then the project's own files
//   Attachments / Task files     a folder per task with files or progress photos
//   ... / <task>                 that task's files and its progress photos
// Where you are is kept in ?folder= so Back (the shell goes up one folder) and a shared link work.
// Adding a file (a photo from the camera, or any file) is offered on the project's files to whoever
// may write the Project, and in a task's folder to whoever may write the Task (can_upload, from the
// server; Frappe's upload_file checks the same). Progress photos are still added with an update.
//
// A photo opens in the document viewer (the prototype's lightbox); any other file opens in a new
// tab, as the full app opens it. Every file row has a Download button, and a Remove button for the
// person who added it or who may change its record (api.field_documents.remove_file).
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
	fileHref,
	fileIcon,
	formatFileSize,
	getFieldDocuments,
	getFieldTaskDocuments,
	initialsOf,
	listFieldProjectFiles,
	listFieldTaskFiles,
	listFieldTaskFolders,
	listFieldTaskPhotos,
	uploadFieldDocument,
} from "@/data/fieldDocumentsApi";
import FieldLoadMore from "../components/FieldLoadMore.vue";
import FieldRemoveFileSheet from "../components/FieldRemoveFileSheet.vue";
import { usePagedList } from "../usePagedList";
import { rememberProject } from "../useProjectName";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({ projectId: { type: String, required: true } });
const route = useRoute();
const router = useRouter();

const folder = computed(() => String(route.query.folder || ""));
function go(f) {
	router.replace({ query: f ? { folder: f } : {} });
}

// The counts (over every file, not a page): the project's files and the Task files folder.
const data = ref(null);
const error = ref("");
async function loadCounts() {
	error.value = "";
	try {
		data.value = await getFieldDocuments(props.projectId);
		rememberProject(data.value.project, data.value.project_name);
	} catch (err) {
		error.value = err.message;
		data.value = { project_files: 0, task_files: 0, task_photos: 0, task_folders: 0 };
	}
}

// Each folder's list is read a page at a time, when that folder is opened.
const files = usePagedList((args) => listFieldProjectFiles(props.projectId, args));
const folders = usePagedList((args) => listFieldTaskFolders(props.projectId, args));

// One task's folder: its name and counts, then its files and photos a page at a time.
const openTask = computed(() => (folder.value && folder.value !== "tasks" ? folder.value : ""));
const taskData = ref(null);
const taskError = ref("");
const taskFiles = usePagedList((args) =>
	listFieldTaskFiles(props.projectId, openTask.value, args)
);
const taskPhotos = usePagedList((args) =>
	listFieldTaskPhotos(props.projectId, openTask.value, args)
);
async function loadTask(task) {
	taskData.value = null;
	taskError.value = "";
	try {
		const r = await getFieldTaskDocuments(props.projectId, task);
		if (openTask.value !== task) return;
		taskData.value = r;
		taskFiles.load();
		taskPhotos.load();
	} catch (err) {
		if (openTask.value === task) taskError.value = err.message;
	}
}

watch(
	() => props.projectId,
	() => {
		loadCounts();
		files.loaded.value = false;
		folders.loaded.value = false;
	},
	{ immediate: true }
);
watch(
	[folder, () => props.projectId],
	() => {
		if (!folder.value) {
			if (!files.loaded.value) files.load();
		} else if (folder.value === "tasks") {
			if (!folders.loaded.value) folders.load();
		} else {
			loadTask(openTask.value);
		}
	},
	{ immediate: true }
);

// The search box shows once the project has more than a handful of files, as in the prototype;
// it searches the server, so it finds a file on any page.
const searchable = computed(() => (data.value?.project_files || 0) > 5 || !!files.search.value);

function openFile(f) {
	if (f.is_image) {
		router.push(
			`/p/${encodeURIComponent(props.projectId)}/documents/${encodeURIComponent(f.name)}`
		);
		return;
	}
	window.open(fileHref(f.file_url), "_blank", "noopener");
}

// ---- removing a file: the person who added it, or who may change its record (can_remove) ----
const removing = ref(null);
function onRemoved() {
	removing.value = null;
	loadCounts();
	if (openTask.value) loadTask(openTask.value);
	else if (!folder.value) files.load();
}

// ---- adding files: to the project (top level) or to the open task's folder ---------------
const photoInput = ref(null);
const fileInput = ref(null);
const upload = ref(null); // { name, index, count, progress } while uploading
const canUploadHere = computed(() =>
	openTask.value ? !!taskData.value?.can_upload : !folder.value && !!data.value?.can_upload
);
function pickPhoto() {
	photoInput.value?.click();
}
function pickFiles() {
	fileInput.value?.click();
}
async function onPicked(e) {
	const picked = Array.from(e.target.files || []);
	if (e.target) e.target.value = "";
	if (!picked.length || upload.value) return;
	const task = openTask.value;
	const [doctype, docname] = task ? ["Task", task] : ["Project", props.projectId];
	let done = 0;
	for (const [i, f] of picked.entries()) {
		upload.value = { name: f.name, index: i + 1, count: picked.length, progress: 0 };
		try {
			await uploadFieldDocument(f, doctype, docname, (p) => {
				if (upload.value) upload.value.progress = p;
			});
			done++;
		} catch (err) {
			showToast(__("Could not add {0}: {1}", [f.name, err.message]), "error");
		}
	}
	upload.value = null;
	if (done) showToast(done === 1 ? __("1 file added") : __("{0} files added", [done]));
	// The lists and the counts, from the server.
	loadCounts();
	if (task) {
		if (openTask.value === task) loadTask(task);
		folders.loaded.value = false;
	} else {
		files.load();
	}
}

// Whole strings, so each can be translated.
const COUNTS = {
	file: ["{0} file", "{0} files"],
	photo: ["{0} photo", "{0} photos"],
	task: ["{0} task", "{0} tasks"],
};
function plural(n, kind) {
	return __(COUNTS[kind][n === 1 ? 0 : 1], [n]);
}
</script>

<template>
	<div class="px-4 py-4 pb-10" data-field-documents>
		<!-- where you are -->
		<nav
			class="flex items-center gap-1 text-sm mb-3 min-h-[44px] overflow-x-auto whitespace-nowrap"
			:aria-label="__('Folder')"
		>
			<button
				type="button"
				class="px-1 py-2"
				:class="folder ? 'text-brand-700' : 'text-ink-900 font-semibold'"
				@click="go('')"
			>
				{{ __("Attachments") }}
			</button>
			<template v-if="folder">
				<span class="text-ink-300">/</span>
				<button
					type="button"
					class="px-1 py-2"
					:class="folder === 'tasks' ? 'text-ink-900 font-semibold' : 'text-brand-700'"
					@click="go('tasks')"
				>
					{{ __("Task files") }}
				</button>
			</template>
			<template v-if="openTask && taskData">
				<span class="text-ink-300">/</span>
				<span class="px-1 text-ink-900 font-semibold truncate">{{
					taskData.subject
				}}</span>
			</template>
		</nav>

		<p v-if="error" class="text-sm text-danger-700 mb-3">{{ error }}</p>

		<!-- add files here: the project's own, or the open task's -->
		<input
			ref="photoInput"
			type="file"
			accept="image/*"
			capture="environment"
			class="hidden"
			data-doc-photo-input
			@change="onPicked"
		/>
		<input
			ref="fileInput"
			type="file"
			multiple
			class="hidden"
			data-doc-file-input
			@change="onPicked"
		/>
		<div v-if="canUploadHere" class="mb-4" data-doc-upload>
			<div
				v-if="upload"
				class="border border-ink-200 rounded-2xl px-4 py-3"
				data-doc-uploading
			>
				<p class="text-sm text-ink-900 truncate">
					{{ __("Adding {0} of {1}: {2}", [upload.index, upload.count, upload.name]) }}
				</p>
				<div
					class="mt-2 h-2 rounded-full bg-ink-100 overflow-hidden"
					role="progressbar"
					:aria-valuenow="Math.round(upload.progress * 100)"
					aria-valuemin="0"
					aria-valuemax="100"
				>
					<div
						class="h-full bg-brand-600 transition-all"
						:style="{ width: `${Math.round(upload.progress * 100)}%` }"
					></div>
				</div>
			</div>
			<div v-else class="grid grid-cols-2 gap-2">
				<button
					type="button"
					class="h-12 rounded-xl border border-ink-200 text-base font-medium text-brand-700 active:bg-ink-50"
					data-doc-take-photo
					@click="pickPhoto"
				>
					{{ __("Take photo") }}
				</button>
				<button
					type="button"
					class="h-12 rounded-xl bg-brand-600 text-white text-base font-semibold active:bg-brand-700"
					data-doc-add-files
					@click="pickFiles"
				>
					{{ __("+ Add files") }}
				</button>
			</div>
		</div>

		<p v-if="data === null" class="text-sm text-ink-500">{{ __("Loading…") }}</p>

		<!-- top: Task files, then the project's own files -->
		<template v-else-if="!folder">
			<button
				type="button"
				class="w-full flex items-center gap-3 border border-ink-200 rounded-2xl px-4 py-3 min-h-[64px] text-start active:bg-brand-50"
				data-doc-task-folder
				@click="go('tasks')"
			>
				<span class="text-2xl">📁</span>
				<span class="flex-1 min-w-0">
					<span class="block text-base font-medium text-ink-900">{{
						__("Task files")
					}}</span>
					<span class="block text-sm text-ink-500"
						>{{ plural(data.task_files, "file") }} ·
						{{ plural(data.task_photos, "photo") }} ·
						{{ plural(data.task_folders, "task") }}</span
					>
				</span>
				<span class="text-ink-400 text-xl">›</span>
			</button>

			<div class="flex items-baseline justify-between mt-5 mb-2">
				<p class="text-sm font-medium text-ink-700">
					{{ __("Project files ({0})", [data.project_files]) }}
				</p>
			</div>
			<input
				v-if="searchable"
				v-model="files.search.value"
				type="search"
				:placeholder="__('Search files')"
				class="w-full h-12 px-4 mb-3 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
			/>
			<div class="border border-ink-200 rounded-2xl overflow-hidden">
				<div
					v-for="f in files.rows.value"
					:key="f.name"
					class="flex items-stretch border-b border-ink-100 last:border-0"
				>
					<button
						type="button"
						class="flex-1 min-w-0 flex items-start gap-3 px-4 py-3 min-h-[64px] text-start active:bg-brand-50"
						data-doc-file
						@click="openFile(f)"
					>
						<span class="text-2xl leading-none pt-0.5">{{ fileIcon(f) }}</span>
						<span class="flex-1 min-w-0">
							<span class="block text-base text-ink-900 break-words">{{
								f.file_name
							}}</span>
							<span class="block text-xs text-ink-500 mt-0.5"
								>{{ __("Document") }} · {{ formatFileSize(f.file_size) }} ·
								{{ fmtDate(f.creation) }}</span
							>
							<span
								v-if="f.owner_name"
								class="flex items-center gap-1.5 mt-1 text-xs text-ink-500"
							>
								<span
									class="w-5 h-5 rounded-full bg-brand-100 text-brand-700 text-[10px] font-semibold flex items-center justify-center"
									aria-hidden="true"
									>{{ initialsOf(f.owner_name) }}</span
								>{{ f.owner_name }}
							</span>
						</span>
					</button>
					<button
						v-if="f.can_remove"
						type="button"
						class="w-12 flex-shrink-0 flex items-center justify-center text-ink-500 active:bg-danger-50 active:text-danger-700"
						:aria-label="__('Remove {0}', [f.file_name])"
						:title="__('Remove')"
						data-doc-remove
						@click="removing = f"
					>
						<svg
							width="20"
							height="20"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
						>
							<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" />
						</svg>
					</button>
					<a
						:href="fileHref(f.file_url)"
						:download="f.file_name"
						class="w-12 flex-shrink-0 flex items-center justify-center text-ink-500 active:bg-brand-50 active:text-brand-700"
						:aria-label="__('Download {0}', [f.file_name])"
						:title="__('Download')"
						data-doc-download
						><svg
							width="20"
							height="20"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
						>
							<path d="M12 3v12m0 0-4-4m4 4 4-4M5 21h14" /></svg
					></a>
				</div>
				<p
					v-if="files.loading.value && !files.rows.value.length"
					class="px-4 py-8 text-center text-sm text-ink-500"
				>
					{{ __("Loading…") }}
				</p>
				<p
					v-else-if="!files.rows.value.length"
					class="px-4 py-8 text-center text-sm text-ink-500"
				>
					{{ files.search.value ? __("No file matches.") : __("No project files yet.") }}
				</p>
			</div>
			<FieldLoadMore
				:shown="files.rows.value.length"
				:total="files.total.value"
				:has-more="files.hasMore.value"
				:loading="files.loadingMore.value"
				@more="files.loadMore()"
			/>
		</template>

		<!-- Task files: a folder per task -->
		<template v-else-if="folder === 'tasks'">
			<p class="text-sm text-ink-500 mb-3">
				{{ __("Files and progress photos filed against this project's tasks.") }}
			</p>
			<div class="grid gap-2 md:grid-cols-2">
				<button
					v-for="f in folders.rows.value"
					:key="f.task"
					type="button"
					class="w-full flex items-center gap-3 border border-ink-200 rounded-2xl px-4 py-3 min-h-[64px] text-start active:bg-brand-50"
					@click="go(f.task)"
				>
					<span class="text-2xl">📁</span>
					<span class="flex-1 min-w-0">
						<span class="block text-base font-medium text-ink-900 truncate">{{
							f.subject
						}}</span>
						<span class="block text-sm text-ink-500 truncate"
							><template v-if="f.work_package_name"
								>{{ f.work_package_name }} · </template
							>{{ plural(f.files, "file") }} · {{ plural(f.photos, "photo") }}</span
						>
					</span>
					<span class="text-ink-400 text-xl">›</span>
				</button>
				<p
					v-if="folders.loading.value && !folders.rows.value.length"
					class="text-sm text-ink-500"
				>
					{{ __("Loading…") }}
				</p>
				<p
					v-else-if="!folders.rows.value.length"
					class="bg-ink-50 rounded-2xl px-4 py-8 text-center text-sm text-ink-500"
				>
					{{ __("No task on this project has files or progress photos yet.") }}
				</p>
			</div>
			<FieldLoadMore
				:shown="folders.rows.value.length"
				:total="folders.total.value"
				:has-more="folders.hasMore.value"
				:loading="folders.loadingMore.value"
				@more="folders.loadMore()"
			/>
		</template>

		<!-- one task's folder -->
		<template v-else-if="taskData">
			<p class="text-sm font-medium text-ink-700 mb-2">
				{{ __("Files ({0})", [taskData.files]) }}
			</p>
			<div class="border border-ink-200 rounded-2xl overflow-hidden">
				<div
					v-for="f in taskFiles.rows.value"
					:key="f.name"
					class="flex items-stretch border-b border-ink-100 last:border-0"
				>
					<button
						type="button"
						class="flex-1 min-w-0 flex items-start gap-3 px-4 py-3 min-h-[60px] text-start active:bg-brand-50"
						data-doc-task-file
						@click="openFile(f)"
					>
						<span class="text-2xl leading-none pt-0.5">{{ fileIcon(f) }}</span>
						<span class="flex-1 min-w-0">
							<span class="block text-base text-ink-900 break-words">{{
								f.file_name
							}}</span>
							<span class="block text-xs text-ink-500 mt-0.5"
								>{{ formatFileSize(f.file_size) }} · {{ fmtDate(f.creation)
								}}<template v-if="f.owner_name">
									· {{ f.owner_name }}</template
								></span
							>
						</span>
					</button>
					<button
						v-if="f.can_remove"
						type="button"
						class="w-12 flex-shrink-0 flex items-center justify-center text-ink-500 active:bg-danger-50 active:text-danger-700"
						:aria-label="__('Remove {0}', [f.file_name])"
						:title="__('Remove')"
						data-doc-remove
						@click="removing = f"
					>
						<svg
							width="20"
							height="20"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
						>
							<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" />
						</svg>
					</button>
					<a
						:href="fileHref(f.file_url)"
						:download="f.file_name"
						class="w-12 flex-shrink-0 flex items-center justify-center text-ink-500 active:bg-brand-50 active:text-brand-700"
						:aria-label="__('Download {0}', [f.file_name])"
						:title="__('Download')"
						data-doc-download
						><svg
							width="20"
							height="20"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
						>
							<path d="M12 3v12m0 0-4-4m4 4 4-4M5 21h14" /></svg
					></a>
				</div>
				<p v-if="!taskData.files" class="px-4 py-6 text-center text-sm text-ink-500">
					{{ __("No files on this task.") }}
				</p>
			</div>
			<FieldLoadMore
				:shown="taskFiles.rows.value.length"
				:total="taskFiles.total.value"
				:has-more="taskFiles.hasMore.value"
				:loading="taskFiles.loadingMore.value"
				@more="taskFiles.loadMore()"
			/>

			<p class="text-sm font-medium text-ink-700 mt-5 mb-2">
				{{ __("Progress photos ({0})", [taskData.photos]) }}
			</p>
			<div
				v-if="taskData.photos"
				class="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-5 gap-2"
			>
				<div v-for="p in taskPhotos.rows.value" :key="p.name" class="relative">
					<button
						type="button"
						class="w-full text-start rounded-xl overflow-hidden border border-ink-200 active:opacity-80"
						@click="openFile(p)"
					>
						<img
							:src="fileHref(p.file_url)"
							:alt="p.caption || ''"
							class="w-full aspect-[4/3] object-cover bg-ink-50"
							loading="lazy"
						/>
						<span class="block px-2 py-1.5 text-xs text-ink-600"
							>{{ fmtDate(p.entry_date)
							}}<template v-if="p.progress != null">
								· {{ Math.round(p.progress) }}%</template
							></span
						>
					</button>
					<button
						v-if="p.can_remove"
						type="button"
						class="absolute top-1 end-1 w-8 h-8 rounded-full bg-ink-900/70 text-white text-sm flex items-center justify-center"
						:aria-label="__('Remove photo')"
						data-doc-photo-remove
						@click="removing = p"
					>
						✕
					</button>
				</div>
			</div>
			<p v-else class="bg-ink-50 rounded-2xl px-4 py-6 text-center text-sm text-ink-500">
				{{ __("No progress photos yet.") }}
			</p>
			<FieldLoadMore
				:shown="taskPhotos.rows.value.length"
				:total="taskPhotos.total.value"
				:has-more="taskPhotos.hasMore.value"
				:loading="taskPhotos.loadingMore.value"
				@more="taskPhotos.loadMore()"
			/>
		</template>
		<p v-else-if="taskError" class="text-sm text-ink-500">
			{{ __("That task is not on this project.") }}
			<button type="button" class="text-brand-700 min-h-[44px]" @click="go('')">
				{{ __("Back to Attachments") }}
			</button>
		</p>
		<p v-else class="text-sm text-ink-500">{{ __("Loading…") }}</p>
		<FieldRemoveFileSheet
			v-if="removing"
			:file="removing"
			@removed="onRemoved"
			@close="removing = null"
		/>
	</div>
</template>

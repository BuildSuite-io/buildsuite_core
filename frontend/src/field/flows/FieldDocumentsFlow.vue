<script setup>
// /p/:projectId/documents (prototype SiteDocumentsFlow, S231/S493): the project's documents as the
// full app shows them (the project's Attachments tab and each task's files), one folder at a time:
//   Attachments                  the Task files folder, then the project's own files
//   Attachments / Task files     a folder per task with files or progress photos
//   ... / <task>                 that task's files and its progress photos
// Where you are is kept in ?folder= so Back (the shell goes up one folder) and a shared link work.
// Read-only: task files are added on the task, progress photos with an update.
//
// A photo opens in the document viewer (the prototype's lightbox); any other file opens in a new
// tab, as the full app opens it.
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
	fileHref,
	fileIcon,
	formatFileSize,
	getFieldDocuments,
	getFieldTaskDocuments,
	initialsOf,
} from "@/data/fieldDocumentsApi";
import { rememberProject } from "../useProjectName";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({ projectId: { type: String, required: true } });
const route = useRoute();
const router = useRouter();

const folder = computed(() => String(route.query.folder || ""));
function go(f) {
	router.replace({ query: f ? { folder: f } : {} });
}

// The top level and the task folders list come from one read.
const data = ref(null);
const error = ref("");
async function load() {
	error.value = "";
	try {
		data.value = await getFieldDocuments(props.projectId);
		rememberProject(data.value.project, data.value.project_name);
	} catch (err) {
		error.value = err.message;
		data.value = { files: [], task_folders: [] };
	}
}
watch(() => props.projectId, load, { immediate: true });

const projectFiles = computed(() => data.value?.files || []);
const taskFolders = computed(() => data.value?.task_folders || []);
const taskFileCount = computed(() => taskFolders.value.reduce((a, f) => a + f.files, 0));
const taskPhotoCount = computed(() => taskFolders.value.reduce((a, f) => a + f.photos, 0));

// One task's folder, read when it is opened.
const openTask = computed(() => (folder.value && folder.value !== "tasks" ? folder.value : ""));
const taskData = ref(null);
const taskError = ref("");
watch(
	openTask,
	async (task) => {
		taskData.value = null;
		taskError.value = "";
		if (!task) return;
		try {
			const r = await getFieldTaskDocuments(props.projectId, task);
			if (openTask.value === task) taskData.value = r;
		} catch (err) {
			if (openTask.value === task) taskError.value = err.message;
		}
	},
	{ immediate: true }
);

const search = ref("");
const shownFiles = computed(() => {
	const t = search.value.trim().toLowerCase();
	return t
		? projectFiles.value.filter((f) => (f.file_name || "").toLowerCase().includes(t))
		: projectFiles.value;
});

function openFile(f) {
	if (f.is_image) {
		router.push(
			`/p/${encodeURIComponent(props.projectId)}/documents/${encodeURIComponent(f.name)}`
		);
		return;
	}
	window.open(fileHref(f.file_url), "_blank", "noopener");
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

		<p v-if="data === null" class="text-sm text-ink-500">{{ __("Loading…") }}</p>

		<!-- top: Task files, then the project's own files -->
		<template v-else-if="!folder">
			<button
				type="button"
				class="w-full flex items-center gap-3 border border-ink-200 rounded-2xl px-4 py-3 min-h-[64px] text-left active:bg-brand-50"
				data-doc-task-folder
				@click="go('tasks')"
			>
				<span class="text-2xl">📁</span>
				<span class="flex-1 min-w-0">
					<span class="block text-base font-medium text-ink-900">{{
						__("Task files")
					}}</span>
					<span class="block text-sm text-ink-500"
						>{{ plural(taskFileCount, "file") }} ·
						{{ plural(taskPhotoCount, "photo") }} ·
						{{ plural(taskFolders.length, "task") }}</span
					>
				</span>
				<span class="text-ink-400 text-xl">›</span>
			</button>

			<div class="flex items-baseline justify-between mt-5 mb-2">
				<p class="text-sm font-medium text-ink-700">
					{{ __("Project files ({0})", [projectFiles.length]) }}
				</p>
			</div>
			<input
				v-if="projectFiles.length > 5"
				v-model="search"
				type="search"
				:placeholder="__('Search files')"
				class="w-full h-12 px-4 mb-3 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
			/>
			<div class="border border-ink-200 rounded-2xl overflow-hidden">
				<button
					v-for="f in shownFiles"
					:key="f.name"
					type="button"
					class="w-full flex items-start gap-3 px-4 py-3 min-h-[64px] text-left border-b border-ink-100 last:border-0 active:bg-brand-50"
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
				<p v-if="!shownFiles.length" class="px-4 py-8 text-center text-sm text-ink-500">
					{{ search ? __("No file matches.") : __("No project files yet.") }}
				</p>
			</div>
		</template>

		<!-- Task files: a folder per task -->
		<template v-else-if="folder === 'tasks'">
			<p class="text-sm text-ink-500 mb-3">
				{{ __("Files and progress photos filed against this project's tasks.") }}
			</p>
			<div class="grid gap-2 md:grid-cols-2">
				<button
					v-for="f in taskFolders"
					:key="f.task"
					type="button"
					class="w-full flex items-center gap-3 border border-ink-200 rounded-2xl px-4 py-3 min-h-[64px] text-left active:bg-brand-50"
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
					v-if="!taskFolders.length"
					class="bg-ink-50 rounded-2xl px-4 py-8 text-center text-sm text-ink-500"
				>
					{{ __("No task on this project has files or progress photos yet.") }}
				</p>
			</div>
		</template>

		<!-- one task's folder -->
		<template v-else-if="taskData">
			<p class="text-sm font-medium text-ink-700 mb-2">
				{{ __("Files ({0})", [taskData.files.length]) }}
			</p>
			<div class="border border-ink-200 rounded-2xl overflow-hidden">
				<button
					v-for="f in taskData.files"
					:key="f.name"
					type="button"
					class="w-full flex items-start gap-3 px-4 py-3 min-h-[60px] text-left border-b border-ink-100 last:border-0 active:bg-brand-50"
					@click="openFile(f)"
				>
					<span class="text-2xl leading-none pt-0.5">{{ fileIcon(f) }}</span>
					<span class="flex-1 min-w-0">
						<span class="block text-base text-ink-900 break-words">{{
							f.file_name
						}}</span>
						<span class="block text-xs text-ink-500 mt-0.5"
							>{{ formatFileSize(f.file_size) }} · {{ fmtDate(f.creation)
							}}<template v-if="f.owner_name"> · {{ f.owner_name }}</template></span
						>
					</span>
				</button>
				<p
					v-if="!taskData.files.length"
					class="px-4 py-6 text-center text-sm text-ink-500"
				>
					{{ __("No files on this task.") }}
				</p>
			</div>

			<p class="text-sm font-medium text-ink-700 mt-5 mb-2">
				{{ __("Progress photos ({0})", [taskData.photos.length]) }}
			</p>
			<div
				v-if="taskData.photos.length"
				class="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-5 gap-2"
			>
				<button
					v-for="p in taskData.photos"
					:key="p.name"
					type="button"
					class="text-left rounded-xl overflow-hidden border border-ink-200 active:opacity-80"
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
			</div>
			<p v-else class="bg-ink-50 rounded-2xl px-4 py-6 text-center text-sm text-ink-500">
				{{ __("No progress photos yet.") }}
			</p>
		</template>
		<p v-else-if="taskError" class="text-sm text-ink-500">
			{{ __("That task is not on this project.") }}
			<button type="button" class="text-brand-700 min-h-[44px]" @click="go('')">
				{{ __("Back to Attachments") }}
			</button>
		</p>
		<p v-else class="text-sm text-ink-500">{{ __("Loading…") }}</p>
	</div>
</template>

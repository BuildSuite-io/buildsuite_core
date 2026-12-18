<script setup>
// The schedule toolbar: project picker, zoom, grouping, Today, Undo, the Revisions menu (the
// `revisions` slot), + New Task and the task / dependency counts.
import { computed } from "vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import { __ } from "@/utils/translate";

const props = defineProps({
	project: { type: String, default: "" },
	viewMode: { type: String, required: true },
	groupBy: { type: String, required: true },
	undoCount: { type: Number, default: 0 },
	snapBusy: { type: Boolean, default: false },
	canCreateHere: { type: Boolean, default: false },
	allTasks: { type: Array, default: () => [] },
	allDeps: { type: Array, default: () => [] },
});
const emit = defineEmits([
	"update:project",
	"update:viewMode",
	"update:groupBy",
	"today",
	"undo",
	"new-task",
]);

const ZOOM_LABELS = { day: "Day", week: "Week", month: "Month", quarter: "Quarter" };
const selectedProject = computed({
	get: () => props.project,
	set: (v) => emit("update:project", v),
});
function setViewMode(m) {
	emit("update:viewMode", m);
}
function setGroupBy(g) {
	emit("update:groupBy", g);
}
function jumpToToday() {
	emit("today");
}
function onUndo() {
	emit("undo");
}
</script>

<template>
	<div
		class="bg-white border border-ink-200 rounded-t-lg px-3 py-2 flex items-center gap-3 flex-wrap"
	>
		<div class="flex items-center gap-2">
			<label class="text-xs text-ink-500">{{ __("Project") }}</label>
			<DeskLinkPicker
				v-model="selectedProject"
				class="!w-56"
				doctype="Project"
				label-field="project_name"
				value-field="name"
				:search-fields="['project_name', 'custom_project_id', 'name']"
				:placeholder="__('— Pick a project —')"
			/>
		</div>

		<div class="flex border border-ink-200 rounded overflow-hidden">
			<button
				v-for="m in ['day', 'week', 'month', 'quarter']"
				:key="m"
				class="px-3 py-1 text-xs border-s border-ink-200 first:border-s-0"
				:class="viewMode === m ? 'bg-brand-50 text-brand-700' : 'bg-white text-ink-600'"
				@click="setViewMode(m)"
			>
				{{ __(ZOOM_LABELS[m]) }}
			</button>
		</div>

		<div class="flex border border-ink-200 rounded overflow-hidden">
			<button
				class="px-3 py-1 text-xs"
				:class="
					groupBy === 'none' ? 'bg-brand-50 text-brand-700' : 'bg-white text-ink-600'
				"
				@click="setGroupBy('none')"
			>
				{{ __("None") }}
			</button>
			<button
				class="px-3 py-1 text-xs border-s border-ink-200"
				:class="
					groupBy === 'stage' ? 'bg-brand-50 text-brand-700' : 'bg-white text-ink-600'
				"
				@click="setGroupBy('stage')"
			>
				{{ __("By Stage") }}
			</button>
			<button
				class="px-3 py-1 text-xs border-s border-ink-200"
				:class="groupBy === 'wp' ? 'bg-brand-50 text-brand-700' : 'bg-white text-ink-600'"
				@click="setGroupBy('wp')"
			>
				{{ __("By WP") }}
			</button>
		</div>

		<button
			class="text-xs px-2.5 py-1 border border-ink-200 rounded bg-white hover:bg-ink-50"
			@click="jumpToToday"
		>
			{{ __("Today") }}
		</button>

		<!-- Undo the last cascading (group) action -->
		<button
			v-if="selectedProject"
			class="text-xs px-2.5 py-1 border border-ink-200 rounded bg-white hover:bg-ink-50 disabled:opacity-50 disabled:cursor-not-allowed inline-flex items-center gap-1"
			:disabled="!undoCount || snapBusy"
			:title="
				undoCount
					? undoCount === 1
						? __('Undo the last cascade ({0} step available)', [undoCount])
						: __('Undo the last cascade ({0} steps available)', [undoCount])
					: __('Nothing to undo — undo captures cascading (multi-task) changes')
			"
			@click="onUndo"
		>
			<span>↶ {{ __("Undo") }}</span>
			<span
				v-if="undoCount"
				class="text-[10px] px-1 rounded bg-ink-100 text-ink-600 tabular-nums"
				>{{ undoCount }}</span
			>
		</button>

		<!-- Revisions: named restore points -->
		<slot name="revisions" />

		<button v-if="canCreateHere" class="desk-save-btn" @click="emit('new-task')">
			{{ __("+ New Task") }}
		</button>

		<div class="ms-auto text-xs text-ink-500 flex items-center gap-3">
			<span>{{ __("{0} tasks", [allTasks.length]) }}</span>
			<span v-if="allDeps.length">· {{ __("{0} dependencies", [allDeps.length]) }}</span>
			<span class="text-ink-400 italic hidden md:inline">{{
				__("Ctrl + scroll to zoom")
			}}</span>
		</div>
	</div>
</template>

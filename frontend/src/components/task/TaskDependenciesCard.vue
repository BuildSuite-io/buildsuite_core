<script setup>
// The Task page's Dependencies card (prototype S135): predecessors (stored on Task.depends_on) and
// successors (inferred by a reverse query), each with its type and lag. The page owns the data and
// the add / edit dialog; this card emits which row and role ('pred' or 'succ') to act on.
import { RouterLink } from "vue-router";
import { __ } from "@/utils/translate";

defineProps({
	task: { type: Object, default: null },
	deps: { type: Object, required: true }, // { predecessors: [], successors: [] }
	canEditDeps: { type: Boolean, default: false },
});
const emit = defineEmits(["add-predecessor", "add-successor", "edit", "delete"]);

function openAddPredecessor() {
	emit("add-predecessor");
}
function openAddSuccessor() {
	emit("add-successor");
}
function openEditDep(dep, role) {
	emit("edit", dep, role);
}
function deleteDep(dep, role) {
	emit("delete", dep, role);
}

function lagLabel(d) {
	const n = Number(d) || 0;
	return n === 0 ? "" : n > 0 ? `+${n}d` : `${n}d`;
}
function depTypeTitle(t) {
	return t === "FS"
		? __("Finish to Start")
		: t === "SS"
		? __("Start to Start")
		: __("Finish to Finish");
}
</script>

<template>
	<!-- Dependencies — predecessors (stored) + successors (inferred). Per the prototype. -->
	<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
		<div class="flex items-center justify-between mb-1.5">
			<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
				{{ __("Dependencies") }}
			</div>
			<RouterLink
				:to="task?.projectId ? `/schedule?project=${task.projectId}` : '/schedule'"
				class="text-[10px] text-brand-700 hover:underline"
				>{{ __("Open Gantt") }} <span class="bidi-arrow">→</span></RouterLink
			>
		</div>

		<!-- Predecessors -->
		<div class="mb-2">
			<div class="flex items-center justify-between text-[10px] text-ink-500 mb-1">
				<span>{{ __("Predecessors") }} ({{ deps.predecessors.length }})</span>
				<button
					v-if="canEditDeps"
					@click="openAddPredecessor"
					class="text-brand-700 hover:underline"
					:title="__('Add a task this one depends on')"
				>
					+ {{ __("Add") }}
				</button>
			</div>
			<ul v-if="deps.predecessors.length" class="space-y-1">
				<li
					v-for="dep in deps.predecessors"
					:key="dep.task"
					class="group flex items-center gap-1.5 text-xs"
				>
					<span
						class="text-[10px] font-mono px-1.5 py-0.5 bg-ink-100 text-ink-700 rounded-full flex-shrink-0"
						:title="depTypeTitle(dep.dependency_type)"
						>{{ dep.dependency_type }}</span
					>
					<RouterLink
						:to="`/tasks/${dep.task}`"
						class="flex-1 min-w-0 truncate text-ink-900 hover:text-brand-700"
						>{{ dep.subject }}</RouterLink
					>
					<span
						v-if="lagLabel(dep.lag_days)"
						class="text-[10px] text-ink-500 tabular-nums flex-shrink-0"
						>{{ lagLabel(dep.lag_days) }}</span
					>
					<div
						v-if="canEditDeps"
						class="opacity-0 group-hover:opacity-100 flex items-center gap-0.5 flex-shrink-0"
					>
						<button
							@click="openEditDep(dep, 'pred')"
							class="px-1 py-0.5 text-ink-500 hover:text-ink-900"
							:title="__('Edit')"
						>
							✎
						</button>
						<button
							@click="deleteDep(dep, 'pred')"
							class="px-1 py-0.5 text-danger-700 hover:bg-danger-50 rounded"
							:title="__('Delete')"
						>
							🗑
						</button>
					</div>
				</li>
			</ul>
			<div v-else class="text-[11px] text-ink-400 italic">{{ __("None") }}</div>
		</div>

		<!-- Successors (inferred) -->
		<div>
			<div class="flex items-center justify-between text-[10px] text-ink-500 mb-1">
				<span>{{ __("Successors") }} ({{ deps.successors.length }})</span>
				<button
					v-if="canEditDeps"
					@click="openAddSuccessor"
					class="text-brand-700 hover:underline"
					:title="__('Add a task that depends on this one')"
				>
					+ {{ __("Add") }}
				</button>
			</div>
			<ul v-if="deps.successors.length" class="space-y-1">
				<li
					v-for="dep in deps.successors"
					:key="dep.task"
					class="group flex items-center gap-1.5 text-xs"
				>
					<span
						class="text-[10px] font-mono px-1.5 py-0.5 bg-ink-100 text-ink-700 rounded-full flex-shrink-0"
						:title="depTypeTitle(dep.dependency_type)"
						>{{ dep.dependency_type }}</span
					>
					<RouterLink
						:to="`/tasks/${dep.task}`"
						class="flex-1 min-w-0 truncate text-ink-900 hover:text-brand-700"
						>{{ dep.subject }}</RouterLink
					>
					<span
						v-if="lagLabel(dep.lag_days)"
						class="text-[10px] text-ink-500 tabular-nums flex-shrink-0"
						>{{ lagLabel(dep.lag_days) }}</span
					>
					<div
						v-if="canEditDeps"
						class="opacity-0 group-hover:opacity-100 flex items-center gap-0.5 flex-shrink-0"
					>
						<button
							@click="openEditDep(dep, 'succ')"
							class="px-1 py-0.5 text-ink-500 hover:text-ink-900"
							:title="__('Edit')"
						>
							✎
						</button>
						<button
							@click="deleteDep(dep, 'succ')"
							class="px-1 py-0.5 text-danger-700 hover:bg-danger-50 rounded"
							:title="__('Delete')"
						>
							🗑
						</button>
					</div>
				</li>
			</ul>
			<div v-else class="text-[11px] text-ink-400 italic">{{ __("None") }}</div>
		</div>
	</div>
</template>

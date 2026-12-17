<script setup>
// The toolbar's Revisions dropdown: name and save a revision, restore or delete a saved one.
// The page runs the saves (useScheduleSnapshots); this only holds whether the menu is open.
import { ref, computed } from "vue";
import { __ } from "@/utils/translate";

const props = defineProps({
	revisions: { type: Array, default: () => [] },
	label: { type: String, default: "" },
	snapBusy: { type: Boolean, default: false },
	canEditAny: { type: Boolean, default: false },
});
const emit = defineEmits(["update:label", "save", "restore", "delete"]);

const revisionsOpen = ref(false);
const newRevisionLabel = computed({
	get: () => props.label,
	set: (v) => emit("update:label", v),
});
// Enter in the name field saves only when the Save button would: it is hidden for a user who
// can't edit the schedule and disabled while a snapshot call runs.
function onSaveRevision() {
	if (!props.canEditAny || props.snapBusy) return;
	emit("save");
}
function onRestoreRevision(snap) {
	emit("restore", snap);
}
function onDeleteRevision(snap) {
	emit("delete", snap);
}
</script>

<template>
	<div class="relative">
		<button
			class="text-xs px-2.5 py-1 border border-ink-200 rounded bg-white hover:bg-ink-50 inline-flex items-center gap-1"
			:class="revisionsOpen ? 'bg-ink-50' : ''"
			@click="revisionsOpen = !revisionsOpen"
		>
			<span>{{ __("Revisions") }}</span>
			<span
				v-if="revisions.length"
				class="text-[10px] px-1 rounded bg-ink-100 text-ink-600 tabular-nums"
				>{{ revisions.length }}</span
			>
			<span class="text-ink-400">▾</span>
		</button>
		<div
			v-if="revisionsOpen"
			class="fixed inset-0 z-[55]"
			@click="revisionsOpen = false"
		></div>
		<div
			v-if="revisionsOpen"
			class="absolute end-0 top-full mt-1 z-[56] w-80 bg-white border border-ink-200 rounded-md shadow-fp-lg"
		>
			<div class="p-2 border-b border-ink-100 flex items-center gap-1.5">
				<input
					v-model="newRevisionLabel"
					type="text"
					:placeholder="__('Name this revision…')"
					class="desk-input !py-1 !text-xs flex-1"
					:aria-label="__('Revision name')"
					@keydown.enter="onSaveRevision"
				/>
				<button
					v-if="canEditAny"
					class="text-xs px-2.5 py-1 rounded bg-ink-900 text-white hover:bg-ink-800 disabled:opacity-50"
					:disabled="snapBusy || !newRevisionLabel.trim()"
					@click="onSaveRevision"
				>
					{{ __("Save") }}
				</button>
			</div>
			<div class="max-h-72 overflow-y-auto scrollbar-thin py-1">
				<div
					v-if="!revisions.length"
					class="px-3 py-4 text-center text-[11px] text-ink-400 italic"
				>
					{{ __("No saved revisions yet. Save one to snapshot the current schedule.") }}
				</div>
				<div
					v-for="rev in revisions"
					:key="rev.name"
					class="px-3 py-2 hover:bg-ink-50 flex items-center gap-2 group/rev"
				>
					<div class="min-w-0 flex-1">
						<div class="text-xs text-ink-900 truncate font-medium">
							{{ rev.label }}
						</div>
						<div class="text-[10px] text-ink-500 tabular-nums">
							{{ __("{0} tasks", [rev.task_count]) }} ·
							{{ rev.creation ? rev.creation.slice(0, 16) : "" }}
						</div>
					</div>
					<button
						v-if="canEditAny"
						class="text-[11px] px-2 py-0.5 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 rounded"
						:disabled="snapBusy"
						@click="onRestoreRevision(rev)"
					>
						{{ __("Restore") }}
					</button>
					<button
						v-if="canEditAny"
						class="text-[11px] px-1.5 py-0.5 text-ink-400 hover:text-danger-600"
						:title="__('Delete revision')"
						@click="onDeleteRevision(rev)"
					>
						✕
					</button>
				</div>
			</div>
		</div>
	</div>
</template>

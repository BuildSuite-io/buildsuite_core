<script setup>
// After a date change that shifts dependents: list the downstream moves and ask whether to
// apply the cascade. `previewState` is the page's { rootTaskId, rootAfter, moves } (null when
// closed); the page runs Apply / Cancel.
import { fmtShort } from "@/composables/useScheduleTimeline";
import { __ } from "@/utils/translate";

const props = defineProps({
	previewState: { type: Object, default: null },
	allTasks: { type: Array, default: () => [] },
});
const emit = defineEmits(["confirm", "cancel"]);

function confirmCascade() {
	emit("confirm");
}
function cancelCascade() {
	emit("cancel");
}
function taskName(id) {
	return (props.allTasks.find((t) => t.id === id) || {}).name || id;
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="previewState"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-4"
			@click="cancelCascade"
		>
			<div class="bg-white rounded-lg shadow-fp-lg max-w-xl w-full" @click.stop>
				<div
					class="px-5 py-3 border-b border-ink-100 bg-gradient-to-r from-warning-50 to-white rounded-t-lg flex items-center justify-between"
				>
					<div>
						<div class="text-sm font-semibold text-ink-900">
							{{ __("Reschedule downstream?") }}
						</div>
						<div class="text-[11px] text-ink-500 mt-0.5">
							{{
								previewState.moves.length === 1
									? __("{0} downstream task would shift forward", [
											previewState.moves.length,
									  ])
									: __("{0} downstream tasks would shift forward", [
											previewState.moves.length,
									  ])
							}}
						</div>
					</div>
					<button
						class="text-ink-400 hover:text-ink-700 text-lg leading-none"
						@click="cancelCascade"
					>
						×
					</button>
				</div>
				<div class="px-5 py-4 max-h-[60vh] overflow-y-auto">
					<div
						class="grid gap-2 text-xs"
						style="grid-template-columns: minmax(140px, 1.4fr) 1fr 1fr"
					>
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ __("Task") }}
						</div>
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ __("From") }}
						</div>
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ __("To") }}
						</div>
						<template v-for="m in previewState.moves" :key="m.task">
							<div class="text-ink-900 truncate" :title="taskName(m.task)">
								{{ taskName(m.task) }}
							</div>
							<div class="text-ink-700">
								{{ fmtShort(m.old_start || m.old_end) }}
								<span class="bidi-arrow">→</span>
								{{ fmtShort(m.old_end) }}
							</div>
							<div class="text-brand-700 font-medium">
								{{ fmtShort(m.new_start || m.new_end) }}
								<span class="bidi-arrow">→</span>
								{{ fmtShort(m.new_end) }}
							</div>
						</template>
					</div>
					<p class="text-[11px] text-ink-500 mt-4 italic">
						{{
							__(
								"Cancel keeps your dragged task at its new dates but leaves dependents flagged for conflict — you can resolve them manually or reschedule again later."
							)
						}}
					</p>
				</div>
				<div
					class="px-5 py-3 border-t border-ink-100 flex items-center justify-end gap-2 bg-ink-50/40 rounded-b-lg"
				>
					<button
						class="text-xs px-3 py-1.5 border border-ink-200 rounded hover:bg-white"
						@click="cancelCascade"
					>
						{{ __("Cancel") }}
					</button>
					<button
						class="text-xs px-3 py-1.5 bg-ink-900 text-white rounded hover:bg-ink-800"
						@click="confirmCascade"
					>
						{{ __("Apply cascade") }}
					</button>
				</div>
			</div>
		</div>
	</Teleport>
</template>

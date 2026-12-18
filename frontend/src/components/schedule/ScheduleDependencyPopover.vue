<script setup>
// Click a dependency arrow: edit its type / lag, or delete it. `popoverDep` is the page's
// { dep, x, y } (null when closed); type and lag are edited on a copy that is handed back on
// save. The page applies the save / delete.
import { ref, watch } from "vue";
import { __ } from "@/utils/translate";

const props = defineProps({
	popoverDep: { type: Object, default: null },
	canEditAny: { type: Boolean, default: false },
});
const emit = defineEmits(["close", "save", "delete"]);

const dep = ref(null);
watch(
	() => props.popoverDep,
	(p) => {
		dep.value = p ? { ...p.dep } : null;
	},
	{ immediate: true }
);
function applyPopover() {
	emit("save", dep.value);
}
function deleteFromPopover() {
	emit("delete");
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="popoverDep"
			class="fixed bg-white border border-ink-200 rounded-lg shadow-fp-lg p-3 z-[65] w-64"
			:style="{ left: popoverDep.x + 'px', top: popoverDep.y + 'px' }"
			@click.stop
		>
			<div class="text-[11px] uppercase tracking-wider text-ink-500 mb-2 font-medium">
				{{ __("Dependency") }}
			</div>
			<div class="text-xs text-ink-700 mb-2 font-mono">
				{{ popoverDep.dep.predecessor }} <span class="bidi-arrow">→</span>
				{{ popoverDep.dep.successor }}
			</div>
			<div class="flex items-center gap-2 mb-2">
				<label class="text-[11px] text-ink-500 w-12">{{ __("Type") }}</label>
				<select
					v-model="dep.dependency_type"
					:disabled="!canEditAny"
					class="text-xs px-2 py-1 border border-ink-200 rounded bg-white flex-1"
				>
					<option value="FS">{{ __("FS — Finish to Start") }}</option>
					<option value="SS">{{ __("SS — Start to Start") }}</option>
					<option value="FF">{{ __("FF — Finish to Finish") }}</option>
				</select>
			</div>
			<div class="flex items-center gap-2 mb-3">
				<label class="text-[11px] text-ink-500 w-12">{{ __("Lag") }}</label>
				<input
					type="number"
					v-model.number="dep.lag"
					:disabled="!canEditAny"
					class="text-xs px-2 py-1 border border-ink-200 rounded bg-white flex-1"
				/>
				<span class="text-[11px] text-ink-500">{{ __("days") }}</span>
			</div>
			<p class="text-[10px] text-ink-400 mb-3 italic">
				{{ __("Negative lag = lead (overlap allowed).") }}
			</p>
			<div class="flex items-center justify-between gap-2">
				<button
					v-if="canEditAny"
					class="text-xs px-2 py-1 text-danger-700 hover:bg-danger-50 rounded"
					@click="deleteFromPopover"
				>
					{{ __("Delete") }}
				</button>
				<div class="ms-auto flex items-center gap-2">
					<button
						class="text-xs px-2 py-1 border border-ink-200 rounded hover:bg-ink-50"
						@click="emit('close')"
					>
						{{ __("Close") }}
					</button>
					<button
						v-if="canEditAny"
						class="text-xs px-2.5 py-1 bg-ink-900 text-white rounded hover:bg-ink-800"
						@click="applyPopover"
					>
						{{ __("Save") }}
					</button>
				</div>
			</div>
		</div>
		<div v-if="popoverDep" class="fixed inset-0 z-[64]" @click="emit('close')"></div>
	</Teleport>
</template>

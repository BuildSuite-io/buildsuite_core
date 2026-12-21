<script setup>
// Progress on one line (prototype S515/S519): [315] m³ of 420 = 75%, or [24] %. Only the number is
// typed: the unit and the total are the task's and are changed on the task, through "Change unit or
// total on the task", shown to whoever may edit the task. On the task page's File progress entry
// dialog and New Progress Entry; the task forms use ProgressMeasureFields.
import { computed } from "vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import { fmtQty, pctFromQty } from "@/utils/progressMeasure";
import { __ } from "@/utils/translate";

const props = defineProps({
	measure: { type: Object, required: true }, // taskMeasure(task)
	pct: { type: [Number, String], default: 0 },
	qty: { type: [Number, String], default: 0 },
	minPct: { type: Number, default: 0 }, // the task's current %, the least a percent entry takes
	canEditOnTask: { type: Boolean, default: false },
	errors: { type: Object, default: () => ({}) }, // { progressQty?, progressPct? }
});
const emit = defineEmits(["update:pct", "update:qty", "edit-task", "input"]);

const done = computed({
	get: () => (props.measure.byQty ? props.qty : props.pct),
	set: (v) => {
		emit(props.measure.byQty ? "update:qty" : "update:pct", v);
		emit("input");
	},
});
</script>

<template>
	<DeskField
		name="progress_pct"
		:label="__('Progress done')"
		required
		:error="errors.progressQty || errors.progressPct || ''"
		:hint="__('The total done so far, not today\'s alone.')"
	>
		<div class="flex flex-wrap items-center gap-2 text-sm text-ink-700">
			<div class="w-28">
				<DeskInput
					v-model="done"
					data-test="field-progress"
					type="number"
					:min="measure.byQty ? 0 : minPct"
					:max="measure.total"
					:step="measure.byQty ? 'any' : 1"
					:aria-label="__('Progress done')"
				/>
			</div>
			<span data-test="progress-unit" class="font-medium">{{ measure.uom }}</span>
			<template v-if="measure.byQty">
				<span data-test="progress-total" class="tabular-nums">{{
					__("of {0}", [fmtQty(measure.total)])
				}}</span>
				<span data-test="progress-pct" class="tabular-nums text-ink-900 font-medium"
					>= {{ pctFromQty(qty, measure.total) }}%</span
				>
			</template>
			<button
				v-if="canEditOnTask"
				type="button"
				data-test="progress-edit-task"
				class="text-xs text-brand-700 hover:underline"
				@click="emit('edit-task')"
			>
				{{ __("Change unit or total on the task") }}
			</button>
		</div>
	</DeskField>
</template>

<script setup>
// "Set up the work": an estimate's groups become work packages and its lines tasks. One block for
// the estimate's window and for the won quotation's or tender's, so both ask the same things: how
// much, which groups, and whether the quantities go into the tasks.
//
// v-model is { work, groupIds, withQuantities }; other keys on it are kept.
import { computed } from "vue";
import ChoiceCards from "@/components/desk/ChoiceCards.vue";
import { fmtINR } from "@/utils/format";
import { workToAdd } from "@/utils/projectSetup";
import { __ } from "@/utils/translate";

const props = defineProps({
	groups: { type: Array, required: true },
	modelValue: { type: Object, required: true },
	// The project already has some of this work: show what is new.
	setup: { type: Boolean, default: false },
});
const emit = defineEmits(["update:modelValue"]);

const adds = computed(() => workToAdd(props.groups, props.modelValue));
const set = (patch) => emit("update:modelValue", { ...props.modelValue, ...patch });
function toggle(name) {
	const ids = props.modelValue.groupIds;
	set({ groupIds: ids.includes(name) ? ids.filter((x) => x !== name) : [...ids, name] });
}
const options = computed(() => [
	{
		key: "tasks",
		label: __("Work packages and tasks"),
		sub: __("A work package per group, a task per line."),
	},
	{ key: "packages", label: __("Work packages only"), sub: __("Add tasks later.") },
	...(props.setup
		? []
		: [
				{
					key: "none",
					label: __("Nothing for now"),
					sub: __("Set it up later from the estimate."),
				},
		  ]),
]);
function note(g) {
	if (!props.setup) return __("{0} line(s)", [g.item_count]);
	if (g.has_work_package && !g.new_tasks) return __("All set up");
	const lines = __("{0} new of {1} line(s)", [g.new_tasks, g.item_count]);
	return `${
		g.has_work_package ? __("Has its work package") : __("New work package")
	} · ${lines}`;
}
</script>

<template>
	<div class="space-y-4" data-test="work-from-estimate">
		<ChoiceCards
			:label="__('Set up the work')"
			:model-value="modelValue.work"
			:options="options"
			@update:model-value="(v) => set({ work: v })"
		/>
		<div v-if="modelValue.work !== 'none'">
			<div class="flex items-center justify-between mb-1.5">
				<div class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Groups") }}
					<span class="normal-case tracking-normal font-normal"
						>·
						{{
							__("{0} of {1} ticked", [modelValue.groupIds.length, groups.length])
						}}</span
					>
				</div>
				<div class="flex items-center gap-3 text-xs">
					<button
						type="button"
						class="text-brand-700 hover:underline"
						@click="set({ groupIds: groups.map((g) => g.name) })"
					>
						{{ __("All") }}
					</button>
					<button
						type="button"
						class="text-brand-700 hover:underline"
						@click="set({ groupIds: [] })"
					>
						{{ __("None") }}
					</button>
				</div>
			</div>
			<div v-if="!groups.length" class="text-xs text-ink-500 py-2">
				{{ __("This BOQ has no groups.") }}
			</div>
			<div
				v-else
				class="border border-ink-200 divide-y divide-ink-100 max-h-64 overflow-y-auto rounded-md"
			>
				<label
					v-for="g in groups"
					:key="g.name"
					class="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-ink-50"
					:data-test="`work-group-${g.code}`"
				>
					<input
						type="checkbox"
						class="accent-brand-600"
						:checked="modelValue.groupIds.includes(g.name)"
						@change="toggle(g.name)"
					/>
					<span class="font-mono text-xs text-ink-500 w-8 shrink-0">{{ g.code }}</span>
					<span class="flex-1 min-w-0">
						<span class="text-sm text-ink-900">{{ g.group_name }}</span>
						<span class="block text-[11px] text-ink-500">{{ note(g) }}</span>
					</span>
					<span class="text-xs text-ink-700 tabular-nums whitespace-nowrap">{{
						fmtINR(g.amount)
					}}</span>
				</label>
			</div>
		</div>

		<div v-if="modelValue.work === 'tasks' && adds.tasks" class="text-xs leading-relaxed">
			<label v-if="adds.measured" class="flex items-start gap-2.5 cursor-pointer">
				<input
					type="checkbox"
					class="accent-brand-600 mt-0.5"
					:checked="modelValue.withQuantities"
					data-test="work-quantities"
					@change="set({ withQuantities: $event.target.checked })"
				/>
				<span>
					<span class="block text-sm text-ink-900">{{
						__("Carry the quantities into the tasks")
					}}</span>
					<span class="block text-ink-500">
						{{
							__(
								"Site records the quantity done, such as 60 of 240 m³, instead of a percentage."
							)
						}}
						<template v-if="adds.measured < adds.tasks">{{
							__(
								"{0} of {1} lines have a quantity to measure; the rest stay in percent.",
								[adds.measured, adds.tasks]
							)
						}}</template>
					</span>
				</span>
			</label>
			<p v-else class="text-ink-500">
				{{
					__(
						"These lines have no quantity to measure, so their tasks are tracked in percent."
					)
				}}
			</p>
		</div>
	</div>
</template>

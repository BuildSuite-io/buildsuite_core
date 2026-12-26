<script setup>
// The measurement sheet behind one line: everything measured to date.
import { computed, ref } from "vue";
import ClaimDialog from "@/components/client-bill/ClaimDialog.vue";
import { qtyText, sheetRowQty, sheetRowUsed } from "@/utils/clientClaim";
import { __ } from "@/utils/translate";

const props = defineProps({
	line: { type: Object, required: true },
	rows: { type: Array, required: true },
	saving: { type: Boolean, default: false },
});
const emit = defineEmits(["close", "save"]);
const blank = () => ({
	description: "",
	nos: "",
	length: "",
	breadth: "",
	depth: "",
	is_deduction: false,
});
const DIMENSIONS = [
	{ key: "nos", label: __("Nos") },
	{ key: "length", label: __("Length") },
	{ key: "breadth", label: __("Breadth") },
	{ key: "depth", label: __("Depth") },
];
const sheet = ref(
	props.rows.length
		? props.rows.map((r) => ({
				...blank(),
				...Object.fromEntries(Object.keys(blank()).map((k) => [k, r[k] ?? ""])),
				is_deduction: !!r.is_deduction,
		  }))
		: [blank()]
);
const used = computed(() => sheet.value.filter(sheetRowUsed));
const total = computed(() => used.value.reduce((a, r) => a + sheetRowQty(r), 0));
</script>

<template>
	<ClaimDialog
		wide
		:title="__('Measurement sheet · {0}', [line.code])"
		:sub="
			__(
				'Everything measured to date, not only this period. The total becomes the quantity done to date.'
			)
		"
		@close="emit('close')"
	>
		<table class="w-full text-xs" style="min-width: 620px">
			<thead>
				<tr class="text-[10px] uppercase tracking-wider text-ink-500 text-start">
					<th class="pb-1 text-start">{{ __("Description") }}</th>
					<th v-for="d in DIMENSIONS" :key="d.key" class="text-start">{{ d.label }}</th>
					<th class="text-start">{{ __("Deduct") }}</th>
					<th class="text-end">{{ __("Quantity") }}</th>
					<th></th>
				</tr>
			</thead>
			<tbody>
				<tr v-for="(r, i) in sheet" :key="i">
					<td class="pe-2 py-1">
						<input
							v-model="r.description"
							class="desk-input"
							:aria-label="__('Description')"
						/>
					</td>
					<td v-for="d in DIMENSIONS" :key="d.key" class="pe-2 py-1">
						<input
							v-model="r[d.key]"
							type="number"
							step="any"
							class="desk-input !w-20"
							:aria-label="d.label"
						/>
					</td>
					<td class="py-1">
						<input
							v-model="r.is_deduction"
							type="checkbox"
							class="accent-brand-600"
							:aria-label="__('Deduct')"
						/>
					</td>
					<td class="py-1 text-end tabular-nums">
						{{ sheetRowUsed(r) ? qtyText(sheetRowQty(r)) : "" }}
					</td>
					<td class="ps-2">
						<button
							type="button"
							class="text-ink-400 hover:text-danger-700"
							:aria-label="__('Remove row')"
							@click="sheet.splice(i, 1)"
						>
							×
						</button>
					</td>
				</tr>
			</tbody>
		</table>
		<button
			type="button"
			class="text-xs text-brand-700 hover:underline mt-1"
			@click="sheet.push(blank())"
		>
			{{ __("+ Add row") }}
		</button>
		<template #total>{{ __("Total") }} {{ qtyText(total) }} {{ __(line.uom || "") }}</template>
		<template #action>
			<button
				type="button"
				class="desk-save-btn"
				:disabled="saving"
				@click="emit('save', used)"
			>
				{{ __("Save sheet") }}
			</button>
		</template>
	</ClaimDialog>
</template>

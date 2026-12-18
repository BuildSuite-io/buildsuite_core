<script setup>
// The collapsible "Subcontractor Invoice reference" (the subcontractor's own invoice number and date),
// edited in place on the bill.
import { __ } from "@/utils/translate";

defineProps({
	bill: { type: Object, required: true },
	editable: { type: Boolean, required: true },
});
const showRefs = defineModel("showRefs", { type: Boolean, required: true });
</script>

<template>
	<!-- Optional Subcontractor Invoice reference (collapsed until one is set) -->
	<div class="mb-4 border border-ink-200 rounded-lg overflow-hidden">
		<button
			type="button"
			class="w-full flex items-center justify-between px-4 py-2.5 hover:bg-ink-50 transition-colors"
			@click="showRefs = !showRefs"
		>
			<span class="text-xs font-medium text-ink-700 flex items-center gap-2">
				{{ __("Subcontractor Invoice reference") }}
				<span class="text-[10px] text-ink-400 font-normal normal-case">{{
					__("optional")
				}}</span>
				<span
					v-if="!showRefs && (bill.supplier_invoice_no || bill.supplier_invoice_date)"
					class="text-[10px] px-1.5 py-0.5 bg-info-50 text-info-700 rounded-full"
					>{{ bill.supplier_invoice_no || __("set") }}</span
				>
			</span>
			<span
				class="text-ink-400 text-xs transition-transform"
				:class="showRefs ? 'rotate-180' : ''"
				>▾</span
			>
		</button>
		<div v-if="showRefs" class="px-4 pb-4 pt-1 border-t border-ink-100">
			<div class="grid grid-cols-2 gap-4">
				<div>
					<label
						class="block text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>{{ __("Subcontractor Invoice No") }}</label
					>
					<input
						v-model="bill.supplier_invoice_no"
						:readonly="!editable"
						type="text"
						:placeholder="__('e.g. SI-2026-0042')"
						class="desk-input"
					/>
				</div>
				<div>
					<label
						class="block text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>{{ __("Subcontractor Invoice Date") }}</label
					>
					<input
						v-model="bill.supplier_invoice_date"
						:readonly="!editable"
						type="date"
						class="desk-input"
					/>
				</div>
			</div>
			<p class="text-[10px] text-ink-400 mt-2">
				{{
					__(
						"The subcontractor's own invoice / bill number — carries to the Purchase Invoice."
					)
				}}
			</p>
		</div>
	</div>
</template>

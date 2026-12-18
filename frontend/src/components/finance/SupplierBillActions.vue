<script setup>
// Supplier bill page header: the status pills, Print, and the lifecycle buttons: Delete / Edit /
// Submit (Draft), Pay / Cancel (Submitted), or the active workflow's transitions.
import { useRouter } from "vue-router";
import StatusBadge from "@/components/StatusBadge.vue";
import { usePermissions } from "@/composables/usePermissions";
import { __ } from "@/utils/translate";

defineProps({
	bill: { type: Object, required: true },
	statusPills: { type: Array, default: () => [] },
	payment: { type: Object, required: true },
	isDraft: { type: Boolean, default: false },
	isSubmitted: { type: Boolean, default: false },
	busy: { type: Boolean, default: false },
	wfActive: { type: Boolean, default: false },
	wfTransitions: { type: Array, default: () => [] },
});
const emit = defineEmits(["print", "delete", "submit", "pay", "cancel", "workflow-action"]);
const router = useRouter();
const { canEdit, canDelete, canSubmit, canCreate } = usePermissions();

const onPrint = () => emit("print");
const onDelete = () => emit("delete");
const onSubmit = () => emit("submit");
const openPay = () => emit("pay");
const onCancel = () => emit("cancel");
const onWorkflowAction = (action) => emit("workflow-action", action);
</script>

<template>
	<div class="flex items-center gap-2">
		<StatusBadge v-for="s in statusPills" :key="s" :status="s" size="xs" />
		<button
			type="button"
			class="text-xs px-2.5 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md flex items-center gap-1.5"
			@click="onPrint"
		>
			<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
				<path
					stroke-linecap="round"
					stroke-linejoin="round"
					stroke-width="1.75"
					d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z"
				/>
			</svg>
			{{ __("Print / PDF") }}
		</button>
		<button
			v-if="isDraft && canDelete('supplierBill')"
			type="button"
			class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-danger-600 rounded-md"
			:disabled="busy"
			@click="onDelete"
		>
			{{ __("Delete") }}
		</button>
		<button
			v-if="isDraft && canEdit('supplierBill')"
			type="button"
			class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
			@click="router.push(`/project-finance/supplier-bills/${bill.name}/edit`)"
		>
			{{ __("Edit") }}
		</button>
		<!-- Plain docstatus lifecycle (no workflow configured) -->
		<button
			v-if="!wfActive && isDraft && canSubmit('supplierBill')"
			type="button"
			class="text-xs desk-save-btn"
			:disabled="busy"
			@click="onSubmit"
		>
			{{ __("Submit") }}
		</button>
		<button
			v-if="isSubmitted && payment.outstanding > 0.01 && canCreate('advance')"
			type="button"
			class="text-xs desk-save-btn"
			:disabled="busy"
			@click="openPay"
		>
			{{ __("Pay") }}
		</button>
		<button
			v-if="!wfActive && isSubmitted && canSubmit('supplierBill')"
			type="button"
			class="text-xs px-3 py-1.5 border border-warning-300 bg-warning-50 hover:bg-warning-100 text-warning-700 font-medium rounded-md"
			:disabled="busy"
			@click="onCancel"
		>
			{{ __("Cancel") }}
		</button>
		<!-- Workflow transitions (active workflow) -->
		<button
			v-for="t in wfActive ? wfTransitions : []"
			:key="t.action"
			type="button"
			class="text-xs desk-save-btn"
			:disabled="busy"
			@click="onWorkflowAction(t.action)"
		>
			{{ __(t.action) }}
		</button>
	</div>
</template>

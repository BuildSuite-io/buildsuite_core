<script setup>
// Add / edit a BOQ sub-item (a line of an item's rate analysis). `modal` is
// { mode: "add", itemId, parentUnit } or { mode: "edit", id, parentUnit, subItem }.
import { computed, ref } from "vue";
import { createDataAdapter } from "@/data/adapters";
import { useDataStore } from "@/stores";
import { usePermissions } from "@/composables/usePermissions";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import { showToast } from "@/utils/appToast";
import { parseFrappeError } from "@/utils/frappeError";
import { fmtINR, currencySymbol } from "@/utils/format";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { __ } from "@/utils/translate";

const props = defineProps({
	modal: { type: Object, required: true },
	boqId: { type: String, required: true },
	// The Construction Rate Master catalog (the page loads it once).
	rateMasterOptions: { type: Array, default: () => [] },
});
const emit = defineEmits(["close", "saved"]);
const adapter = createDataAdapter(useDataStore());
const { canEdit } = usePermissions();

const si = props.modal.subItem;
const form = ref(
	props.modal.mode === "edit"
		? {
				rateMasterId: si.rateMasterId || null,
				description: si.description,
				qtyPerUnit: si.qtyPerUnit,
				rate: si.rate,
		  }
		: { rateMasterId: null, description: "", qtyPerUnit: 0, rate: 0 }
);

function onRateMasterPick(rateMasterId) {
	if (!rateMasterId) return;
	const rm = props.rateMasterOptions.find((r) => r.id === rateMasterId);
	if (rm) {
		form.value.description = rm.description;
		form.value.rate = rm.currentRate;
	}
}
const amountPreview = computed(
	() => (Number(form.value.qtyPerUnit) || 0) * (Number(form.value.rate) || 0)
);

async function saveSubItem() {
	const f = form.value;
	if (!f.description.trim() || Number(f.qtyPerUnit) <= 0) {
		showToast(__("Description and a non-zero quantity per unit are required."), "error");
		return;
	}
	// A rate typed over the Rate Master's is kept as an override: the server otherwise takes the
	// master's rate when the link is made, and Refresh rates leaves an overridden rate alone.
	const rm = f.rateMasterId && props.rateMasterOptions.find((r) => r.id === f.rateMasterId);
	const payload = {
		rate_master: f.rateMasterId || null,
		description: f.description.trim(),
		qty_per_unit: Number(f.qtyPerUnit) || 0,
		rate: Number(f.rate) || 0,
	};
	if (!f.rateMasterId) payload.rate_overridden = 0;
	else if (rm) payload.rate_overridden = Number(f.rate) !== Number(rm.currentRate) ? 1 : 0;
	try {
		if (props.modal.mode === "add") {
			await adapter.create("BOQ Sub Item", {
				boq: props.boqId,
				boq_item: props.modal.itemId,
				...payload,
			});
		} else {
			await adapter.update("BOQ Sub Item", props.modal.id, payload);
		}
		emit("saved");
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to save sub-item"), "error");
	}
}
</script>

<template>
	<!-- ========== Sub-item modal (add + edit) ========== -->
	<div
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-4"
		@click="emit('close')"
	>
		<div
			class="bg-white border border-ink-200 shadow-fp-lg w-full max-w-lg"
			style="border-radius: 2px"
			@click.stop
		>
			<div class="px-4 py-3 border-b border-ink-200 flex items-center">
				<h2 class="text-sm font-semibold text-ink-900">
					{{
						modal.mode === "add"
							? __("New sub-item · rate analysis")
							: __("Edit sub-item")
					}}
				</h2>
				<button
					type="button"
					@click="emit('close')"
					class="ms-auto text-ink-400 hover:text-ink-900"
					:aria-label="__('Close')"
				>
					<svg
						class="w-4 h-4"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('x')"
					/>
				</button>
			</div>
			<div class="p-4 space-y-3">
				<DeskField
					:label="__('From Rate Master')"
					:hint="
						__(
							'Optional · pick to auto-fill description + rate. The rate is copied once; use Refresh rates to take later Rate Master changes.'
						)
					"
				>
					<DeskSelect
						:model-value="form.rateMasterId"
						@update:model-value="
							(v) => {
								form.rateMasterId = v || null;
								onRateMasterPick(v);
							}
						"
					>
						<option :value="null">{{ __("— Manual entry —") }}</option>
						<option v-for="rm in rateMasterOptions" :key="rm.id" :value="rm.id">
							{{ rm.code }} · {{ rm.description }} · {{ currencySymbol()
							}}{{ rm.currentRate }} {{ __("per") }} {{ rm.unit }}
						</option>
					</DeskSelect>
				</DeskField>
				<DeskField :label="__('Description')" required>
					<DeskInput
						v-model="form.description"
						:placeholder="__('e.g. Mason (skilled), Cement OPC 53, Vibrator needle…')"
					/>
				</DeskField>
				<div class="grid grid-cols-3 gap-3">
					<DeskField
						:label="__('Qty per unit')"
						required
						:hint="__('per {0}', [modal.parentUnit || __('unit')])"
					>
						<DeskInput v-model="form.qtyPerUnit" type="number" />
					</DeskField>
					<DeskField :label="`${__('Rate')} (${currencySymbol()})`">
						<DeskInput v-model="form.rate" type="number" />
					</DeskField>
					<DeskField :label="__('Amount')" :hint="__('qty × rate (auto)')">
						<div class="desk-input bg-ink-50 text-end tabular-nums">
							{{ fmtINR(amountPreview) }}
						</div>
					</DeskField>
				</div>
			</div>
			<div class="px-4 py-2 border-t border-ink-200 flex items-center justify-end gap-2">
				<button
					type="button"
					@click="emit('close')"
					class="text-xs text-ink-600 hover:text-ink-900 px-2 py-1"
				>
					{{ __("Cancel") }}
				</button>
				<button
					v-if="canEdit('boq')"
					type="button"
					@click="saveSubItem"
					class="desk-save-btn"
				>
					{{ modal.mode === "add" ? __("Create sub-item") : __("Save changes") }}
				</button>
			</div>
		</div>
	</div>
</template>

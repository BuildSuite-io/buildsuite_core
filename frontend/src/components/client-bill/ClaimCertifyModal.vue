<script setup>
// Record what the client, or their consultant, certified.
import { computed, reactive, ref } from "vue";
import ClaimDialog from "@/components/client-bill/ClaimDialog.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import { certifyClientBill } from "@/data/clientBillApi";
import { fromInput, isPercent, showQty, toInput } from "@/utils/clientClaim";
import { toDateInputValue } from "@/utils/dateInput";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({ bill: { type: Object, required: true } });
const emit = defineEmits(["close", "done"]);

const TODAY = toDateInputValue(new Date());
const reference = ref("");
const certifiedOn = ref(TODAY);
const answers = reactive(
	Object.fromEntries(
		props.bill.lines.map((l) => [
			l.code,
			{ value: toInput(l, l.claimed_qty_to_date), reason: "" },
		])
	)
);
const error = ref("");
const saving = ref(false);

// An untouched line keeps the exact claimed quantity: a rounded percent would come back a hair
// different and ask for a reason.
function certified(l) {
	const v = answers[l.code].value;
	if (v === "" || v == null) return null;
	return Number(v) === toInput(l, l.claimed_qty_to_date)
		? l.claimed_qty_to_date
		: fromInput(l, v);
}
const isCut = (l) => certified(l) !== null && certified(l) < l.claimed_qty_to_date - 1e-6;
const gross = computed(() =>
	props.bill.lines.reduce(
		(a, l) => a + Math.round(((certified(l) ?? 0) - l.previous_qty) * l.rate * 100) / 100,
		0
	)
);
async function save() {
	saving.value = true;
	error.value = "";
	try {
		emit(
			"done",
			await certifyClientBill(props.bill.name, {
				certificate_ref: reference.value,
				certified_on: certifiedOn.value,
				lines: props.bill.lines.map((l) => ({
					code: l.code,
					certified_qty_to_date: certified(l),
					reason: answers[l.code].reason,
				})),
			})
		);
	} catch (err) {
		error.value = err.message;
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<ClaimDialog
		wide
		:title="__('Record the client\'s certificate')"
		:sub="
			__(
				'Enter what the client or their consultant certified to date. Anything they cut can be claimed again next time.'
			)
		"
		@close="emit('close')"
	>
		<div class="grid grid-cols-2 gap-3 mb-3">
			<DeskField :label="__('Certificate reference')">
				<DeskInput v-model="reference" />
			</DeskField>
			<DeskField :label="__('Certified on')" required>
				<DeskInput v-model="certifiedOn" type="date" :max="TODAY" />
			</DeskField>
		</div>
		<div class="overflow-x-auto">
			<table class="w-full text-xs" style="min-width: 620px">
				<thead>
					<tr
						class="text-[10px] uppercase tracking-wider text-ink-500 border-b border-ink-200"
					>
						<th class="py-1 text-start">{{ __("BOQ line") }}</th>
						<th class="text-end">{{ __("Claimed to date") }}</th>
						<th class="text-end">{{ __("Certified to date") }}</th>
						<th class="ps-3 text-start">{{ __("Reason if less") }}</th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="l in bill.lines" :key="l.code" class="border-b border-ink-100">
						<td class="py-2 pe-2">
							<span class="font-mono text-ink-500">{{ l.code }}</span>
							{{ l.description }}
						</td>
						<td class="text-end tabular-nums whitespace-nowrap">
							{{ showQty(l, l.claimed_qty_to_date) }}
							{{ isPercent(l) ? "" : __(l.uom || "") }}
						</td>
						<td class="text-end whitespace-nowrap ps-2">
							<input
								v-model="answers[l.code].value"
								type="number"
								min="0"
								step="any"
								class="desk-input !w-24 text-end"
								:data-test="`certify-${l.code}`"
								:aria-label="__('Certified to date for {0}', [l.code])"
							/>
							<span class="ms-1 text-ink-500">{{
								isPercent(l) ? "%" : __(l.uom || "")
							}}</span>
						</td>
						<td class="ps-3">
							<input
								v-if="isCut(l)"
								v-model="answers[l.code].reason"
								class="desk-input"
								:placeholder="__('Required')"
								:data-test="`reason-${l.code}`"
								:aria-label="__('Reason for {0}', [l.code])"
							/>
						</td>
					</tr>
				</tbody>
			</table>
		</div>
		<p v-if="error" class="text-xs text-danger-700 mt-2" role="alert">{{ error }}</p>
		<template #total>{{ __("Certified this period") }} {{ fmtINR(gross) }}</template>
		<template #action>
			<button
				type="button"
				class="desk-save-btn"
				data-test="certify-save"
				:disabled="saving"
				@click="save"
			>
				{{ __("Save certificate") }}
			</button>
		</template>
	</ClaimDialog>
</template>

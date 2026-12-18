<script setup>
// Link (adjust) the supplier's unlinked advance payments against this bill, ERPNext-native: a
// draft adjusts via the Purchase Invoice `advances` table, a submitted bill via Payment
// Reconciliation. Each advance starts at the allocation that settles as much of the outstanding as
// it allows. Emits "linked" ({payment_entry, amount}) once an advance is linked (the page closes
// this and reloads the bill), "close" to dismiss.
import { reactive, ref } from "vue";
import { usePermissions } from "@/composables/usePermissions";
import { linkSupplierBillAdvance } from "@/data/supplierBillApi";
import { fmtDate, fmtCurrency } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	bill: { type: Object, required: true },
	// On-account advances to this supplier that can still be adjusted.
	availableAdvances: { type: Array, default: () => [] },
	// What the advance can still settle: outstanding (submitted) or grand − advances (draft).
	remainingOutstanding: { type: Number, default: 0 },
});
const emit = defineEmits(["close", "linked"]);
const { canCreate } = usePermissions();
// Every figure on a bill is in that bill's own currency.
const fmtDoc = (v) => fmtCurrency(v, props.bill?.currency);

const adv = ref({ error: "", saving: "" });
const advAlloc = reactive({});
for (const a of props.availableAdvances)
	advAlloc[a.payment_entry] = Math.min(Number(a.unallocated), props.remainingOutstanding);
const close = () => emit("close");

async function doLink(a) {
	const amt = Number(advAlloc[a.payment_entry]) || 0;
	if (amt <= 0) {
		adv.value.error = __("Enter an amount greater than zero.");
		return;
	}
	if (amt > Number(a.unallocated) + 0.01) {
		adv.value.error = __("Only {0} is unadjusted on {1}.", [
			fmtDoc(a.unallocated),
			a.payment_entry,
		]);
		return;
	}
	// No more than the bill still owes: a submitted bill's adjustment is capped to its outstanding
	// on the server, so a larger amount would be reported as linked when it was not.
	if (amt > props.remainingOutstanding + 0.01) {
		adv.value.error = __("Can't exceed the outstanding {0}.", [
			fmtDoc(props.remainingOutstanding),
		]);
		return;
	}
	adv.value.saving = a.payment_entry;
	adv.value.error = "";
	try {
		await linkSupplierBillAdvance({
			name: props.bill.name,
			payment_entry: a.payment_entry,
			amount: amt,
		});
		emit("linked", { payment_entry: a.payment_entry, amount: amt });
	} catch (err) {
		adv.value.error = err.message || __("Could not link the advance.");
	} finally {
		adv.value.saving = "";
	}
}
</script>

<template>
	<!-- Link advance modal -->
	<div
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6 overflow-y-auto"
		@click.self="close()"
	>
		<div
			class="bg-white border border-ink-200 w-full max-w-lg shadow-xl rounded-xl flex flex-col max-h-[85vh]"
			@click.stop
		>
			<header
				class="px-4 py-3 border-b border-ink-200 flex items-center justify-between flex-shrink-0"
			>
				<h2 class="text-sm font-semibold text-ink-900">
					{{ __("Link advance payment") }}
				</h2>
				<button type="button" class="text-ink-400 hover:text-ink-900" @click="close()">
					✕
				</button>
			</header>
			<div class="px-4 py-4 overflow-y-auto flex-1 space-y-3">
				<div class="text-xs text-ink-600">
					{{ __("Unlinked advances paid to") }}
					<span class="font-medium text-ink-900">{{ bill.supplier_name }}</span
					>{{ __(". Current outstanding") }}
					<span class="font-semibold text-ink-900 tabular-nums">{{
						fmtDoc(remainingOutstanding)
					}}</span>
					{{
						__(
							"— the suggested allocation settles as much of it as each advance allows."
						)
					}}
				</div>
				<div v-if="availableAdvances.length" class="space-y-2">
					<div
						v-for="a in availableAdvances"
						:key="a.payment_entry"
						class="border border-ink-200 rounded-lg px-3 py-2.5"
					>
						<div class="flex items-center justify-between gap-2">
							<div class="min-w-0">
								<div class="font-mono text-xs text-ink-900 truncate">
									{{ a.payment_entry }}
								</div>
								<div class="text-[11px] text-ink-500">
									{{ fmtDate(a.date)
									}}<span v-if="a.mode_of_payment">
										· {{ a.mode_of_payment }}</span
									>
								</div>
							</div>
							<div class="text-end flex-shrink-0">
								<div class="text-xs text-ink-500">{{ __("Unallocated") }}</div>
								<div class="text-sm font-semibold text-ink-900 tabular-nums">
									{{ fmtDoc(a.unallocated) }}
								</div>
							</div>
						</div>
						<div class="flex items-center gap-2 mt-2">
							<label
								class="text-[10px] uppercase tracking-wider text-ink-500 font-medium flex-shrink-0"
								>{{ __("Adjust") }}</label
							>
							<input
								v-model.number="advAlloc[a.payment_entry]"
								type="number"
								min="0"
								:max="a.unallocated"
								class="flex-1 text-sm px-2.5 py-1.5 border border-ink-200 rounded-md text-end tabular-nums focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
							/>
							<button
								v-if="canCreate('advance')"
								type="button"
								class="text-xs px-3 py-1.5 bg-brand-600 hover:bg-brand-700 text-white font-medium rounded-md flex-shrink-0 disabled:opacity-60"
								:disabled="adv.saving === a.payment_entry"
								@click="doLink(a)"
							>
								{{ adv.saving === a.payment_entry ? __("Linking…") : __("Link") }}
							</button>
						</div>
					</div>
				</div>
				<div v-else class="text-xs text-ink-400 italic py-2">
					{{ __("No unlinked advances left for this supplier.") }}
				</div>
				<div v-if="adv.error" class="text-[11px] text-danger-600">{{ adv.error }}</div>
			</div>
		</div>
	</div>
</template>

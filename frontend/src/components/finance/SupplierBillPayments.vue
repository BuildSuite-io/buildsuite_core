<script setup>
// Supplier bill payments (plain Payment Entries) and Advance Payments (ERPNext PI "Advance
// Payments"): the advances adjusted against the bill, with link / unlink.
import DeskLink from "@/components/desk/DeskLink.vue";
import { usePermissions } from "@/composables/usePermissions";
import { fmtDate, fmtCurrency } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	bill: { type: Object, required: true },
	payments: { type: Array, default: () => [] },
	linkedAdvances: { type: Array, default: () => [] },
	availableAdvances: { type: Array, default: () => [] },
	canLink: { type: Boolean, default: false },
	advanceAdjusted: { type: Number, default: 0 },
	unlinkedTotal: { type: Number, default: 0 },
});
const emit = defineEmits(["link-advance", "unlink"]);
const { canCreate } = usePermissions();
// Every figure on a bill is in that bill's own currency.
const fmtDoc = (v) => fmtCurrency(v, props.bill?.currency);

const openLinkAdvance = () => emit("link-advance");
const unlinkAdvance = (row) => emit("unlink", row);
</script>

<template>
	<!-- payments + advances -->
	<div class="grid grid-cols-1 gap-4">
		<section class="space-y-4">
			<!-- payments -->
			<div
				v-if="payments.length"
				class="bg-white border border-ink-200 rounded-lg overflow-hidden"
			>
				<div
					class="bg-ink-50 px-4 py-2 border-b border-ink-200 text-[11px] uppercase tracking-wider font-semibold text-ink-700"
				>
					{{ __("Payments ({0})", [payments.length]) }}
				</div>
				<div
					v-for="p in payments"
					:key="p.payment_entry"
					class="flex items-center justify-between px-4 py-2.5 border-t border-ink-100 text-sm gap-2"
				>
					<span class="text-ink-600 min-w-0 truncate"
						>{{ fmtDate(p.date)
						}}<span v-if="p.mode_of_payment"> · {{ p.mode_of_payment }}</span></span
					>
					<span class="flex items-center gap-2 flex-shrink-0">
						<DeskLink
							:to="`/app/payment-entry/${p.payment_entry}`"
							class="font-mono text-[11px] text-ink-500"
							>{{ p.payment_entry }}</DeskLink
						>
						<span class="tabular-nums text-success-700 font-medium">{{
							fmtDoc(p.amount)
						}}</span>
					</span>
				</div>
			</div>

			<!-- Advance Payments (ERPNext PI "Advance Payments") -->
			<div
				v-if="linkedAdvances.length || (canLink && availableAdvances.length)"
				class="bg-white border border-ink-200 rounded-lg overflow-hidden"
			>
				<div
					class="bg-ink-50 px-4 py-2 border-b border-ink-200 flex items-center justify-between gap-3"
				>
					<span
						class="text-[11px] uppercase tracking-wider font-semibold text-ink-700"
						>{{ __("Advance Payments") }}</span
					>
					<button
						v-if="canLink && availableAdvances.length && canCreate('advance')"
						type="button"
						class="text-xs text-brand-700 hover:underline"
						@click="openLinkAdvance"
					>
						{{ __("+ Link advance") }}
					</button>
				</div>
				<template v-if="linkedAdvances.length">
					<div
						v-for="row in linkedAdvances"
						:key="row.payment_entry"
						class="flex items-center justify-between px-4 py-2.5 border-t border-ink-100 text-sm gap-2"
					>
						<DeskLink
							:to="`/app/payment-entry/${row.payment_entry}`"
							class="font-mono text-xs text-ink-900 min-w-0 truncate"
							>{{ row.payment_entry }}</DeskLink
						>
						<span class="flex items-center gap-2 flex-shrink-0">
							<span class="tabular-nums text-info-700 font-medium">{{
								fmtDoc(row.allocated)
							}}</span>
							<button
								v-if="canLink && canCreate('advance')"
								type="button"
								class="text-ink-400 hover:text-danger-600 text-xs"
								:title="__('Unlink {0}', [row.payment_entry])"
								@click="unlinkAdvance(row)"
							>
								✕
							</button>
						</span>
					</div>
					<div
						class="px-4 py-2 border-t border-ink-100 flex items-center justify-between text-[11px]"
					>
						<span class="uppercase tracking-wider text-ink-500 font-medium">{{
							__("Total advance adjusted")
						}}</span>
						<span class="tabular-nums font-semibold text-ink-900">{{
							fmtDoc(advanceAdjusted)
						}}</span>
					</div>
				</template>
				<div v-else class="px-4 py-3 text-xs text-ink-400 italic border-t border-ink-100">
					{{
						__("No advances linked yet — {0} has {1} unallocated.", [
							bill.supplier_name,
							fmtDoc(unlinkedTotal),
						])
					}}
				</div>
			</div>
		</section>
	</div>
</template>

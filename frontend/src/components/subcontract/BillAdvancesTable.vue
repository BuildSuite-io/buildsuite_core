<script setup>
// Advance Payments: the subcontractor's on-account advances adjusted against a submitted bill, with
// Link and Unlink.
import { fmtDate, fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

defineProps({
	bill: { type: Object, required: true },
	isSubmitted: { type: Boolean, required: true },
	linkedAdvances: { type: Array, required: true },
	availableAdvances: { type: Array, required: true },
	advanceAdjusted: { type: Number, required: true },
	unlinkedTotal: { type: Number, required: true },
	canLinkAdv: { type: Boolean, required: true },
});
const emit = defineEmits(["link-advance", "unlink"]);
const openLinkAdvance = () => emit("link-advance");
const unlinkAdvance = (row) => emit("unlink", row);

function advAccountName(account) {
	// Accounts are named "<Name> - <CompanyAbbr>"; show just the name for a cleaner table.
	if (!account) return "—";
	return account.replace(/ - [A-Z0-9]+$/, "") || account;
}
</script>

<template>
	<!-- Advance Payments — the subcontractor's on-account advances adjusted against this
		     bill's PI. Below the totals (matches the prototype); available after submit. -->
	<section
		v-if="isSubmitted && (linkedAdvances.length || availableAdvances.length)"
		class="mt-6 bg-white border border-ink-200 rounded-lg overflow-hidden"
	>
		<div
			class="bg-ink-50 px-4 py-2 border-b border-ink-200 flex items-center justify-between gap-3"
		>
			<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
				{{ __("Advance Payments") }}
			</h3>
			<button
				v-if="canLinkAdv && availableAdvances.length"
				type="button"
				class="text-xs text-brand-700 hover:underline"
				@click="openLinkAdvance"
			>
				{{ __("+ Link advance") }}
			</button>
		</div>
		<table v-if="linkedAdvances.length" class="w-full text-xs">
			<thead class="bg-white text-ink-500 uppercase tracking-wider text-[10px]">
				<tr>
					<th class="text-start px-3 py-2">{{ __("Advance") }}</th>
					<th class="text-start px-3 py-2 w-28">{{ __("Paid on") }}</th>
					<th class="text-start px-3 py-2 w-44">{{ __("Paid from") }}</th>
					<th class="text-end px-3 py-2 w-32">{{ __("Advance amount") }}</th>
					<th class="text-end px-3 py-2 w-32">{{ __("Recovered here") }}</th>
					<th class="w-8"></th>
				</tr>
			</thead>
			<tbody>
				<tr
					v-for="row in linkedAdvances"
					:key="row.payment_entry"
					class="border-t border-ink-100"
				>
					<td class="px-3 py-2 font-mono text-ink-900">{{ row.payment_entry }}</td>
					<td class="px-3 py-2 text-ink-600">
						{{ row.paid_on ? fmtDate(row.paid_on) : "—" }}
					</td>
					<td class="px-3 py-2 text-ink-600">{{ advAccountName(row.paid_from) }}</td>
					<td class="px-3 py-2 text-end tabular-nums text-ink-500">
						{{ row.advance_amount ? fmtINR(row.advance_amount) : "—" }}
					</td>
					<td class="px-3 py-2 text-end tabular-nums text-info-700 font-medium">
						{{ fmtINR(row.allocated) }}
					</td>
					<td class="px-2 py-2 text-center">
						<button
							v-if="canLinkAdv"
							type="button"
							class="text-ink-400 hover:text-danger-600"
							:title="__('Unlink {0}', [row.payment_entry])"
							@click="unlinkAdvance(row)"
						>
							✕
						</button>
					</td>
				</tr>
			</tbody>
			<tfoot>
				<tr class="border-t border-ink-200 bg-ink-50">
					<td
						colspan="4"
						class="px-3 py-2 text-end text-[11px] font-semibold uppercase tracking-wider text-ink-700"
					>
						{{ __("Total advance recovered") }}
					</td>
					<td class="px-3 py-2 text-end tabular-nums text-sm font-semibold text-ink-900">
						{{ fmtINR(advanceAdjusted) }}
					</td>
					<td></td>
				</tr>
			</tfoot>
		</table>
		<div v-else class="px-4 py-3 text-xs text-ink-400 italic">
			{{
				__("No advances linked yet — {0} has {1} unallocated.", [
					bill.subcontractor_name,
					fmtINR(unlinkedTotal),
				])
			}}
		</div>
	</section>
</template>

<script setup>
// The filter row of both tabs on Project Finance › Payments. The state is usePaymentFilters' `f`
// (a shared object, edited in place). The `status` slot is where In review adds its status filter.
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import { fmtINR, currencySymbol } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	f: { type: Object, required: true },
	accountOptions: { type: Array, default: () => [] },
	partyOptions: { type: Array, default: () => [] },
	hasFilters: { type: Boolean, default: false },
	totalIn: { type: Number, default: 0 },
	totalOut: { type: Number, default: 0 },
	count: { type: Number, default: 0 },
	// The count's wording: the Payments tab counts transactions, In review counts payments.
	transactions: { type: Boolean, default: false },
});
const f = props.f;
const emit = defineEmits(["clear"]);

const PAYMENT_TYPES = [
	"Invoice receipt",
	"Customer advance",
	"Bill payment",
	"Supplier advance",
	"Subcontractor advance",
	"Subcontractor payment",
];

function countLabel(n) {
	if (props.transactions)
		return n === 1 ? __("{0} transaction", [n]) : __("{0} transactions", [n]);
	return n === 1 ? __("{0} payment", [n]) : __("{0} payments", [n]);
}
</script>

<template>
	<div class="flex items-center gap-2 flex-wrap" data-payment-filters>
		<input
			v-model="f.search"
			type="text"
			:placeholder="__('Search type, party, account, reference…')"
			class="text-xs px-2.5 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400 w-64 max-w-full"
		/>
		<slot name="status" />
		<select
			v-model="f.type"
			class="text-xs px-2 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
		>
			<option value="">{{ __("All types") }}</option>
			<option v-for="t in PAYMENT_TYPES" :key="t" :value="t">{{ __(t) }}</option>
		</select>
		<select
			v-model="f.dir"
			class="text-xs px-2 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
		>
			<option value="">{{ __("In & out") }}</option>
			<option value="in">{{ __("Money in") }}</option>
			<option value="out">{{ __("Money out") }}</option>
		</select>
		<select
			v-model="f.account"
			class="text-xs px-2 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
		>
			<option value="">{{ __("All accounts") }}</option>
			<option v-for="a in accountOptions" :key="a" :value="a">{{ a }}</option>
		</select>
		<div class="w-52">
			<DeskSearchableSelect
				v-model="f.party"
				:options="partyOptions"
				allow-clear
				:placeholder="__('All parties')"
				:search-placeholder="__('Search parties…')"
			/>
		</div>
		<div class="flex items-center gap-1.5">
			<span class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">{{
				__("From")
			}}</span>
			<input
				v-model="f.from"
				type="date"
				class="text-xs px-2 py-1 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
			/>
			<span class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">{{
				__("To")
			}}</span>
			<input
				v-model="f.to"
				type="date"
				class="text-xs px-2 py-1 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
			/>
		</div>
		<div class="flex items-center gap-1.5">
			<span class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">{{
				currencySymbol()
			}}</span>
			<input
				v-model.number="f.min"
				type="number"
				min="0"
				:placeholder="__('Min')"
				class="text-xs px-2 py-1 border border-ink-200 rounded-md w-20 text-end tabular-nums focus:outline-none focus:ring-2 focus:ring-brand-200"
			/>
			<span class="text-ink-400 text-xs">–</span>
			<input
				v-model.number="f.max"
				type="number"
				min="0"
				:placeholder="__('Max')"
				class="text-xs px-2 py-1 border border-ink-200 rounded-md w-24 text-end tabular-nums focus:outline-none focus:ring-2 focus:ring-brand-200"
			/>
		</div>
		<button
			v-if="hasFilters"
			type="button"
			class="text-[11px] text-danger-600 hover:underline"
			@click="emit('clear')"
		>
			{{ __("Clear filters") }}
		</button>
		<div class="ms-auto flex items-center gap-5 text-xs">
			<div class="flex items-center gap-1.5">
				<span class="text-ink-500">{{ __("In") }}</span>
				<span class="tabular-nums text-success-700 font-medium">{{
					fmtINR(totalIn)
				}}</span>
			</div>
			<div class="flex items-center gap-1.5">
				<span class="text-ink-500">{{ __("Out") }}</span>
				<span class="tabular-nums text-danger-700 font-medium">{{
					fmtINR(totalOut)
				}}</span>
			</div>
			<span class="text-ink-400">{{ countLabel(count) }}</span>
		</div>
	</div>
</template>

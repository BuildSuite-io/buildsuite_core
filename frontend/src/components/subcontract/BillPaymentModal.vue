<script setup>
// Make payment: posts a Payment Entry against the submitted bill inline (no Desk redirect). The page
// owns the form state (`pay`) and records the payment on "save".
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

defineProps({
	pay: { type: Object, required: true },
	bill: { type: Object, required: true },
	payment: { type: Object, required: true },
	payAccounts: { type: Array, required: true },
	payModes: { type: Array, required: true },
});
const emit = defineEmits(["save"]);
const savePayment = () => emit("save");
</script>

<template>
	<!-- Make Payment modal (inline — posts a Payment Entry, no Desk redirect) -->
	<div
		v-if="pay.open"
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6 overflow-y-auto"
		@click.self="pay.open = false"
	>
		<div
			class="bg-white border border-ink-200 w-full max-w-md shadow-xl rounded-xl"
			@click.stop
		>
			<header class="px-4 py-3 border-b border-ink-200 flex items-center justify-between">
				<h2 class="text-sm font-semibold text-ink-900">{{ __("Make payment") }}</h2>
				<button
					type="button"
					class="text-ink-400 hover:text-ink-900"
					@click="pay.open = false"
				>
					✕
				</button>
			</header>
			<div class="px-4 py-4 space-y-3">
				<div class="text-sm text-ink-700">
					{{ __("Pay") }}
					<span class="font-medium">{{ bill.subcontractor_name }}</span>
					{{ __("against") }}
					<span class="font-mono text-xs">{{ bill.ra_no || bill.name }}</span
					>{{ __(". Outstanding") }}
					<span class="font-semibold text-ink-900 tabular-nums">{{
						fmtINR(payment.outstanding)
					}}</span
					>.
				</div>
				<div class="grid grid-cols-2 gap-3">
					<div>
						<label
							class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
							>{{ __("Amount") }} <span class="text-danger-600">*</span></label
						>
						<input
							v-model.number="pay.amount"
							type="number"
							min="0"
							class="w-full text-sm px-2.5 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
						/>
					</div>
					<div>
						<label
							class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
							>{{ __("Date") }}</label
						>
						<input
							v-model="pay.date"
							type="date"
							class="w-full text-sm px-2.5 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
						/>
					</div>
				</div>
				<div>
					<label
						class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>{{ __("Paid from account") }}
						<span class="text-danger-600">*</span></label
					>
					<select
						v-model="pay.account"
						class="w-full text-sm px-2.5 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
					>
						<option value="" disabled>{{ __("Bank / Cash account…") }}</option>
						<option v-for="a in payAccounts" :key="a.name" :value="a.name">
							{{ a.name }} ({{ a.account_type }})
						</option>
					</select>
				</div>
				<div class="grid grid-cols-2 gap-3">
					<div>
						<label
							class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
							>{{ __("Mode of payment") }}</label
						>
						<select
							v-model="pay.mode_of_payment"
							class="w-full text-sm px-2.5 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
						>
							<option v-for="m in payModes" :key="m" :value="m">{{ m }}</option>
						</select>
					</div>
					<div>
						<label
							class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
							>{{ __("Reference no.") }}
							<span class="text-ink-400 normal-case">{{
								__("(optional)")
							}}</span></label
						>
						<input
							v-model="pay.reference_no"
							type="text"
							:placeholder="__('UTR / cheque no.')"
							class="w-full text-sm px-2.5 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
						/>
					</div>
				</div>
			</div>
			<footer class="px-4 py-3 border-t border-ink-200 flex items-center justify-end gap-2">
				<button
					type="button"
					class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
					@click="pay.open = false"
				>
					{{ __("Cancel") }}
				</button>
				<button
					type="button"
					class="text-xs desk-save-btn"
					:disabled="pay.saving"
					@click="savePayment"
				>
					{{ pay.saving ? __("Recording…") : __("Record payment") }}
				</button>
			</footer>
		</div>
	</div>
</template>

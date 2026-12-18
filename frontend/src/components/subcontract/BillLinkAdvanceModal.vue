<script setup>
// Link advance payment: the subcontractor's unlinked advances, each with a suggested amount to adjust
// against the bill. The page owns the state (`adv`, `advAlloc`) and links on "link".
import { fmtDate, fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

defineProps({
	adv: { type: Object, required: true },
	bill: { type: Object, required: true },
	payment: { type: Object, required: true },
	availableAdvances: { type: Array, required: true },
	advAlloc: { type: Object, required: true },
});
const emit = defineEmits(["link"]);
const doLink = (a) => emit("link", a);
</script>

<template>
	<!-- Link advance modal -->
	<div
		v-if="adv.open"
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6 overflow-y-auto"
		@click.self="adv.open = false"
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
				<button
					type="button"
					class="text-ink-400 hover:text-ink-900"
					@click="adv.open = false"
				>
					✕
				</button>
			</header>
			<div class="px-4 py-4 overflow-y-auto flex-1 space-y-3">
				<div class="text-xs text-ink-600">
					{{ __("Unlinked advances paid to") }}
					<span class="font-medium text-ink-900">{{ bill.subcontractor_name }}</span
					>{{ __(". Current outstanding") }}
					<span class="font-semibold text-ink-900 tabular-nums">{{
						fmtINR(payment.outstanding)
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
									{{ fmtINR(a.unallocated) }}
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
					{{ __("No unlinked advances left for this subcontractor.") }}
				</div>
				<div v-if="adv.error" class="text-[11px] text-danger-600">{{ adv.error }}</div>
			</div>
		</div>
	</div>
</template>

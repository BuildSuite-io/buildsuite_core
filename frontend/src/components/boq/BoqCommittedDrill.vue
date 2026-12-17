<script setup>
// Committed drill-down — the submitted PO + Subcontractor WO lines behind a group's or item's
// Committed figure. `drill` is { title, subtitle, entries, total, loading }; the page loads it
// (useBoqCosts). Each line opens its order.
import { useRouter } from "vue-router";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

defineProps({
	drill: { type: Object, required: true },
});
const emit = defineEmits(["close"]);
const router = useRouter();

// Open the document behind a committed entry.
function openCommittedSource(e) {
	if (e.source_doctype === "Purchase Order") {
		router.push(`/procurement/purchase-orders/${e.source_name}`);
	} else if (e.source_doctype === "Subcontractor Work Order") {
		router.push(`/subcontractor-work-orders/${e.source_name}`);
	}
}
</script>

<template>
	<!-- Committed drill-down — the submitted PO + Subcontractor WO lines behind a group's Committed -->
	<div
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6 overflow-y-auto"
		data-test="boq-committed-drill"
		@click.self="emit('close')"
	>
		<div
			class="bg-white border border-ink-200 w-full max-w-2xl shadow-xl rounded-xl"
			@click.stop
		>
			<header
				class="px-4 py-3 border-b border-ink-200 flex items-start justify-between gap-3"
			>
				<div class="min-w-0">
					<h2 class="text-sm font-semibold text-ink-900 truncate">
						{{ drill.title }}
					</h2>
					<p class="text-[11px] text-ink-500">{{ drill.subtitle }}</p>
				</div>
				<button
					type="button"
					class="text-ink-400 hover:text-ink-900 flex-shrink-0"
					@click="emit('close')"
				>
					✕
				</button>
			</header>
			<div class="px-4 py-3">
				<div v-if="drill.loading" class="py-8 text-center text-xs text-ink-400">
					{{ __("Loading…") }}
				</div>
				<div
					v-else-if="!drill.entries.length"
					class="py-8 text-center text-xs text-ink-400"
				>
					{{ __("No submitted orders are coded to this cost code yet.") }}
				</div>
				<table v-else class="w-full text-xs">
					<thead
						class="text-[10px] uppercase tracking-wider text-ink-500 border-b border-ink-200"
					>
						<tr>
							<th class="text-start py-2 pe-2">{{ __("Order") }}</th>
							<th class="text-start py-2 pe-2">
								{{ __("Supplier / subcontractor") }}
							</th>
							<th class="text-start py-2 pe-2">{{ __("Scope / item") }}</th>
							<th class="text-end py-2">{{ __("Amount") }}</th>
						</tr>
					</thead>
					<tbody>
						<tr
							v-for="e in drill.entries"
							:key="e.source_doctype + e.source_name + e.description"
							class="border-b border-ink-100 last:border-0"
							data-test="boq-committed-drill-row"
						>
							<td class="py-2 pe-2">
								<button
									type="button"
									class="text-brand-700 hover:underline text-start"
									@click="openCommittedSource(e)"
								>
									{{ e.source_name }}
								</button>
								<div class="text-[10px] text-ink-400">
									{{
										e.source_doctype === "Purchase Order"
											? __("Purchase Order")
											: __("Work Order")
									}}
								</div>
							</td>
							<td class="py-2 pe-2 text-ink-600">{{ e.party || "—" }}</td>
							<td class="py-2 pe-2 text-ink-600">
								{{ e.description || e.cost_code_label || "—" }}
							</td>
							<td class="py-2 text-end tabular-nums text-ink-900 font-medium">
								{{ fmtINR(e.amount) }}
							</td>
						</tr>
					</tbody>
					<tfoot>
						<tr class="border-t-2 border-ink-200">
							<td
								colspan="3"
								class="py-2 pe-2 text-end text-[10px] uppercase tracking-wider text-ink-500 font-medium"
							>
								{{ __("Total committed") }}
							</td>
							<td class="py-2 text-end tabular-nums text-ink-900 font-semibold">
								{{ fmtINR(drill.total) }}
							</td>
						</tr>
					</tfoot>
				</table>
				<p class="text-[10px] text-ink-400 mt-3">
					{{
						__(
							"Committed = submitted Purchase Orders and Subcontractor Work Orders coded to this group. Cancelling an order removes its line."
						)
					}}
				</p>
			</div>
		</div>
	</div>
</template>

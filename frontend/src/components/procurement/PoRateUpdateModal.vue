<script setup>
// "Update rate master?" after a Purchase Order is submitted: one row per Rate Master whose rate
// differs from the order's line rate, up or down, with the % change. Rows above the Core Settings
// threshold come ticked (the server's `selected`). The parent only opens this when the server
// offers rows (get_po_rate_updates returns none to users who may not update Rate Masters);
// confirming emits the ticked { rate_master, new_rate } pairs. On the z-[60] dialog layer.
import { computed, ref, watch } from "vue";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	open: { type: Boolean, default: false },
	poId: { type: String, default: "" },
	rows: { type: Array, default: () => [] },
	threshold: { type: Number, default: 5 },
	busy: { type: Boolean, default: false },
});
const emit = defineEmits(["close", "confirm"]);

const ticked = ref({});
watch(
	() => props.open,
	(isOpen) => {
		if (isOpen) {
			ticked.value = Object.fromEntries(
				props.rows.map((r) => [r.rate_master, !!r.selected])
			);
		}
	},
	{ immediate: true }
);
const tickedCount = computed(() => Object.values(ticked.value).filter(Boolean).length);

function pctLabel(pct) {
	if (pct === null || pct === undefined) return "—";
	return `${pct > 0 ? "+" : ""}${Number(pct).toFixed(1)}%`;
}
function pctClass(pct) {
	if (pct === null || pct === undefined) return "text-ink-500";
	return pct > 0 ? "text-warning-700" : "text-success-700";
}

function confirm() {
	const updates = props.rows
		.filter((r) => ticked.value[r.rate_master])
		.map((r) => ({ rate_master: r.rate_master, new_rate: r.new_rate }));
	emit("confirm", updates);
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="open"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-end sm:items-center justify-center sm:p-4"
			data-test="po-rate-update-modal"
			@click="emit('close')"
		>
			<div
				class="bg-white w-full sm:max-w-2xl flex flex-col rounded-t-2xl sm:rounded-xl border border-ink-200 shadow-fp-lg max-h-[90vh]"
				role="dialog"
				aria-labelledby="po-rate-update-title"
				@click.stop
			>
				<header
					class="px-5 py-3 border-b border-ink-200 flex items-center justify-between gap-3"
				>
					<div class="min-w-0">
						<h2 id="po-rate-update-title" class="text-sm font-semibold text-ink-900">
							{{ __("Update rate master?") }}
						</h2>
						<p class="text-[11px] text-ink-500 mt-0.5">
							{{
								__(
									"{0} has rates that differ from the Rate Master. Changes of more than {1}%, up or down, are ticked.",
									[poId, threshold]
								)
							}}
						</p>
					</div>
					<button
						type="button"
						class="w-9 h-9 -me-1.5 flex items-center justify-center text-ink-500 hover:text-ink-900 hover:bg-ink-50 rounded-lg"
						:aria-label="__('Close')"
						@click="emit('close')"
					>
						✕
					</button>
				</header>
				<div class="overflow-auto">
					<table class="w-full text-xs">
						<thead class="bg-ink-50 text-ink-500">
							<tr>
								<th class="w-8 px-3 py-2"></th>
								<th class="text-start px-3 py-2 font-medium">
									{{ __("Rate Master") }}
								</th>
								<th class="text-start px-3 py-2 font-medium">
									{{ __("Items in PO") }}
								</th>
								<th class="text-end px-3 py-2 font-medium">
									{{ __("Current rate") }}
								</th>
								<th class="text-end px-3 py-2 font-medium">
									{{ __("PO rate") }}
								</th>
								<th class="text-end px-3 py-2 font-medium">{{ __("Change") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="r in rows"
								:key="r.rate_master"
								class="border-t border-ink-100"
								data-test="po-rate-update-row"
							>
								<td class="px-3 py-2">
									<input
										v-model="ticked[r.rate_master]"
										type="checkbox"
										:aria-label="
											__('Update {0}', [r.rate_name || r.rate_master])
										"
									/>
								</td>
								<td class="px-3 py-2">
									<div class="text-ink-900">
										{{ r.rate_name || r.rate_master }}
									</div>
									<div class="text-[11px] text-ink-500">
										{{ r.rate_code }}<span v-if="r.uom"> · {{ r.uom }}</span>
									</div>
								</td>
								<td class="px-3 py-2 text-ink-700">
									{{ (r.items || []).join(", ") }}
								</td>
								<td class="px-3 py-2 text-end tabular-nums text-ink-700">
									{{ fmtINR(r.current_rate) }}
								</td>
								<td class="px-3 py-2 text-end tabular-nums text-ink-900">
									{{ fmtINR(r.new_rate) }}
								</td>
								<td
									class="px-3 py-2 text-end tabular-nums"
									:class="pctClass(r.change_pct)"
									dir="ltr"
								>
									{{ pctLabel(r.change_pct) }}
								</td>
							</tr>
						</tbody>
					</table>
				</div>
				<p class="px-5 pt-3 text-[11px] text-ink-500">
					{{
						__(
							"Updating records the order in each Rate Master's rate history and affects future estimates only; existing BOQs keep their rates."
						)
					}}
				</p>
				<footer class="px-5 py-3 flex items-center justify-end gap-2">
					<button
						type="button"
						class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
						style="border-radius: 6px"
						data-test="po-rate-update-skip"
						@click="emit('close')"
					>
						{{ __("Skip") }}
					</button>
					<button
						type="button"
						class="desk-save-btn"
						:disabled="busy || !tickedCount"
						data-test="po-rate-update-confirm"
						@click="confirm"
					>
						{{ __("Update {0} rate(s)", [tickedCount]) }}
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>

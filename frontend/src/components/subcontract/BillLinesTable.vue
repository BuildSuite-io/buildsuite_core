<script setup>
// The bill's lines, claimed against the Work Order's schedule of values (or a direct bill's manual
// charge lines), with the gross bill value.
import { fmtINR, LATN, numberLocale } from "@/utils/format";
import { __ } from "@/utils/translate";

defineProps({
	bill: { type: Object, required: true },
	wf: { type: Object, required: true },
	// False for someone without the bill's level-1 read (the Site Engineer): no amounts shown.
	money: { type: Boolean, default: true },
});
</script>

<template>
	<!-- Bill lines -->
	<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
		<div class="bg-ink-50 px-4 py-2 border-b border-ink-200">
			<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
				{{ __("Lines — claimed against schedule of values") }}
			</h3>
		</div>
		<div
			v-if="!bill.is_direct"
			class="px-4 py-2 bg-info-50 border-b border-info-200 text-[11px] text-ink-700"
		>
			<span class="font-medium text-ink-900">{{ __("How qty is computed:") }}</span>
			{{
				__(
					"This period qty = (Measured to date from Certified MBs) − (Previously billed qty). Read-only on this bill — derived at the moment it was raised."
				)
			}}
		</div>
		<div v-else class="px-4 py-2 bg-info-50 border-b border-info-200 text-[11px] text-ink-700">
			<span class="font-medium text-ink-900">{{ __("Direct bill") }}</span> —
			{{ __("manual charge lines, not tied to a Work Order or Measurement Book.") }}
		</div>
		<div class="overflow-x-auto">
			<table class="w-full text-xs" style="min-width: 640px">
				<thead class="bg-white text-ink-500 uppercase tracking-wider text-[10px]">
					<tr>
						<th class="text-start px-3 py-2">
							{{ bill.is_direct ? __("Scope") : __("Scope (from WO)") }}
						</th>
						<th class="text-start px-3 py-2">{{ __("Cost code") }}</th>
						<th v-if="money" class="text-end px-3 py-2">{{ __("Rate") }}</th>
						<th class="text-end px-3 py-2">{{ __("Measured to date") }}</th>
						<th class="text-end px-3 py-2">{{ __("Previously billed") }}</th>
						<th class="text-end px-3 py-2">{{ __("This period qty") }}</th>
						<th v-if="money" class="text-end px-3 py-2">
							{{ __("This period amount") }}
						</th>
					</tr>
				</thead>
				<tbody>
					<tr
						v-for="(l, i) in bill.lines"
						:key="i"
						class="border-t border-ink-100 align-top"
					>
						<td class="px-3 py-2 text-ink-900">{{ l.scope || "—" }}</td>
						<td class="px-3 py-2">
							<span
								v-if="l.cost_code_label"
								class="text-[10px] font-mono px-1.5 py-0.5 rounded bg-info-50 text-info-700"
								>{{ l.cost_code_label }}</span
							>
							<span v-else class="text-[11px] text-ink-400">{{
								__("No cost code")
							}}</span>
							<!-- The bill's code is its Actual; when the work order's differs, say so. -->
							<div
								v-if="
									!bill.is_direct &&
									(l.work_order_cost_code_label || '') !==
										(l.cost_code_label || '')
								"
								class="text-[10px] text-ink-500 mt-0.5"
								data-sub-bill-wo-code
							>
								{{
									__("Work order: {0}", [
										l.work_order_cost_code_label || __("none"),
									])
								}}
							</div>
						</td>
						<td v-if="money" class="px-3 py-2 text-end tabular-nums text-ink-700">
							{{ l.rate ? fmtINR(l.rate) + "/" + (l.uom || "") : "—" }}
						</td>
						<td class="px-3 py-2 text-end tabular-nums text-info-700 font-medium">
							{{
								l.measured_qty_to_date != null
									? Number(l.measured_qty_to_date).toLocaleString(
											numberLocale("INR"),
											LATN
									  ) + (l.uom ? " " + l.uom : "")
									: "—"
							}}
						</td>
						<td class="px-3 py-2 text-end tabular-nums text-ink-500">
							{{
								l.previous_qty != null
									? Number(l.previous_qty).toLocaleString(
											numberLocale("INR"),
											LATN
									  ) + (l.uom ? " " + l.uom : "")
									: "—"
							}}
						</td>
						<td class="px-3 py-2 text-end tabular-nums text-ink-900 font-medium">
							{{
								l.this_period_qty != null
									? Number(l.this_period_qty).toLocaleString(
											numberLocale("INR"),
											LATN
									  ) + (l.uom ? " " + l.uom : "")
									: "—"
							}}
						</td>
						<td
							v-if="money"
							class="px-3 py-2 text-end tabular-nums text-ink-900 font-medium"
						>
							{{ fmtINR(l.this_period_amount) }}
						</td>
					</tr>
				</tbody>
				<tfoot v-if="money">
					<tr class="border-t-2 border-ink-200 bg-ink-50">
						<td
							colspan="6"
							class="px-3 py-2 text-end text-xs font-semibold text-ink-700 uppercase tracking-wider"
						>
							{{ __("Gross bill value") }}
						</td>
						<td
							class="px-3 py-2 text-end tabular-nums text-sm font-semibold text-ink-900"
						>
							{{ fmtINR(wf.gross) }}
						</td>
					</tr>
				</tfoot>
			</table>
		</div>
	</section>
</template>

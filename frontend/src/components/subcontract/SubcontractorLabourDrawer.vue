<script setup>
// One subcontractor in detail, opened from a Labour Count row: the app's right-side drawer on the
// dialog layer. Top to bottom: the money in one strip; each work order with its trades (man-days,
// rate, billed, pending); and the bills with what was paid against each. Read from the report's
// own payload, never worked out here.

import DeskLink from "@/components/desk/DeskLink.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { fmtCurrency, fmtDate } from "@/utils/format";
import { fmtQty } from "@/utils/subconManpower";
import { __ } from "@/utils/translate";

defineProps({
	row: { type: Object, default: null }, // a labour_count row
	canBill: { type: Boolean, default: false },
	// False for someone without the bills' level-1 read (the Site Engineer): no paid / payable.
	money: { type: Boolean, default: true },
});
const emit = defineEmits(["close", "create-bill"]);
</script>

<template>
	<Teleport to="body">
		<div
			v-if="row"
			class="fixed inset-0 z-[60] flex justify-end bg-ink-900/40"
			@click="emit('close')"
		>
			<div
				class="w-full sm:w-[600px] h-full bg-white border-s border-ink-200 shadow-lg flex flex-col"
				role="dialog"
				@click.stop
			>
				<header class="px-5 py-3 border-b border-ink-200 shrink-0">
					<div class="flex items-start gap-3">
						<div class="flex-1 min-w-0">
							<h2 class="text-sm font-semibold text-ink-900">{{ row.name }}</h2>
							<p class="text-[11px] text-ink-500">
								<span v-if="row.trade">{{ row.trade }} · </span>
								{{
									row.work_orders.length === 1
										? __("1 work order")
										: __("{0} work orders", [row.work_orders.length])
								}}
								· {{ __("{0} days on site", [row.days]) }}
							</p>
						</div>
						<button
							type="button"
							class="w-9 h-9 -me-1.5 flex items-center justify-center text-ink-500 hover:text-ink-900 hover:bg-ink-50 rounded-lg"
							:aria-label="__('Close')"
							@click="emit('close')"
						>
							<svg
								class="w-4 h-4"
								fill="none"
								stroke="currentColor"
								viewBox="0 0 24 24"
							>
								<path
									stroke-linecap="round"
									stroke-linejoin="round"
									stroke-width="2"
									d="M6 18L18 6M6 6l12 12"
								/>
							</svg>
						</button>
					</div>
					<div class="grid grid-cols-4 gap-2 mt-3">
						<div>
							<div
								class="text-[10px] uppercase tracking-wider text-ink-500 font-medium"
							>
								{{ __("Man-days") }}
							</div>
							<div class="text-sm font-semibold text-ink-900 tabular-nums">
								{{ fmtQty(row.period_man_days) }}
							</div>
						</div>
						<div v-if="row.not_billed != null">
							<div
								class="text-[10px] uppercase tracking-wider text-ink-500 font-medium"
							>
								{{ __("Not yet billed") }}
							</div>
							<div
								class="text-sm font-semibold tabular-nums"
								:class="row.not_billed > 0 ? 'text-warning-700' : 'text-ink-900'"
							>
								{{ row.not_billed == null ? "—" : fmtCurrency(row.not_billed) }}
							</div>
						</div>
						<div v-if="money">
							<div
								class="text-[10px] uppercase tracking-wider text-ink-500 font-medium"
							>
								{{ __("Paid") }}
							</div>
							<div class="text-sm font-semibold text-ink-900 tabular-nums">
								{{ fmtCurrency(row.paid) }}
							</div>
						</div>
						<div v-if="money">
							<div
								class="text-[10px] uppercase tracking-wider text-ink-500 font-medium"
							>
								{{ __("Still payable") }}
							</div>
							<div
								class="text-sm font-semibold tabular-nums"
								:class="row.outstanding > 0 ? 'text-warning-700' : 'text-ink-900'"
							>
								{{ fmtCurrency(row.outstanding) }}
							</div>
						</div>
					</div>
				</header>

				<div class="flex-1 overflow-y-auto">
					<div
						class="px-5 pt-4 pb-1 text-[10px] uppercase tracking-wider text-ink-500 font-semibold"
					>
						{{ __("Work orders") }}
					</div>
					<div
						v-for="w in row.work_orders"
						:key="w.work_order"
						class="mx-5 mb-3 border border-ink-200 rounded-lg overflow-hidden"
					>
						<div
							class="px-3 py-2 bg-ink-50 border-b border-ink-200 flex items-center gap-2 flex-wrap"
						>
							<DeskLink :to="`/subcontractor-work-orders/${w.work_order}`">{{
								w.work_order
							}}</DeskLink>
							<StatusBadge :status="w.basis" size="xs" />
							<span class="text-[10px] text-ink-500 flex-1 truncate">{{
								w.project_name
							}}</span>
							<button
								v-if="w.man_day && canBill && w.unbilled_entries.length"
								type="button"
								class="desk-save-btn !text-[11px] !py-0.5 !px-2"
								@click="emit('create-bill', w)"
							>
								{{ __("Create bill") }}
							</button>
						</div>
						<table v-if="w.man_day" class="w-full text-xs">
							<thead class="text-[10px] uppercase tracking-wider text-ink-500">
								<tr>
									<th class="text-start px-3 py-1.5 font-medium">
										{{ __("Trade") }}
									</th>
									<th class="text-end px-3 py-1.5 font-medium">
										{{ __("Man-days") }}
									</th>
									<th class="text-end px-3 py-1.5 font-medium">
										{{ __("Billed") }}
									</th>
									<th class="text-end px-3 py-1.5 font-medium">
										{{ __("Pending") }}
									</th>
									<th
										v-if="w.lines.some((l) => l.rate != null)"
										class="text-end px-3 py-1.5 font-medium"
									>
										{{ __("Pending amount") }}
									</th>
								</tr>
							</thead>
							<tbody>
								<tr
									v-for="l in w.lines"
									:key="l.line"
									class="border-t border-ink-100"
								>
									<td class="px-3 py-2 text-ink-900">
										{{ l.trade }}
										<span
											v-if="l.rate != null"
											class="block text-[10px] text-ink-400"
											>{{ __("{0} / man-day", [fmtCurrency(l.rate)]) }}</span
										>
									</td>
									<td class="px-3 py-2 text-end tabular-nums">
										{{ fmtQty(l.man_days) }}
									</td>
									<td class="px-3 py-2 text-end tabular-nums text-ink-600">
										{{ fmtQty(l.billed_qty) }}
									</td>
									<td
										class="px-3 py-2 text-end tabular-nums"
										:class="
											l.pending_qty < 0
												? 'text-danger-700'
												: l.pending_qty > 0
												? 'text-warning-700'
												: 'text-ink-400'
										"
									>
										{{ fmtQty(l.pending_qty) }}
									</td>
									<td
										v-if="l.rate != null"
										class="px-3 py-2 text-end tabular-nums"
										:class="
											l.pending_qty < 0 ? 'text-danger-700' : 'text-ink-900'
										"
									>
										{{ fmtCurrency(l.pending_qty * l.rate) }}
									</td>
								</tr>
							</tbody>
						</table>
						<div v-else class="px-3 py-2 text-xs text-ink-600">
							<span v-for="(md, t) in w.trades" :key="t" class="me-4"
								>{{ t }}
								<span class="tabular-nums text-ink-900">{{ fmtQty(md) }}</span>
								{{ __("man-days") }}</span
							>
							<p class="text-[10px] text-ink-400 mt-1">
								{{ __("Paid on measured work: the count is a cross-check only.") }}
							</p>
						</div>
						<p
							v-if="w.draft_bill"
							class="px-3 py-1.5 border-t border-ink-100 text-[11px] text-warning-700"
						>
							{{
								__("{0} is still a draft: submit it before billing more days.", [
									w.draft_bill,
								])
							}}
						</p>
					</div>

					<div
						class="px-5 pt-2 pb-1 text-[10px] uppercase tracking-wider text-ink-500 font-semibold"
					>
						{{ money ? __("Bills and payments") : __("Bills") }}
					</div>
					<div class="mx-5 mb-5 border border-ink-200 rounded-lg overflow-hidden">
						<div
							v-for="b in row.bills"
							:key="b.name"
							class="px-3 py-2.5 border-b border-ink-100 last:border-b-0"
						>
							<div class="flex items-start gap-3 text-xs">
								<div class="flex-1 min-w-0">
									<DeskLink :to="`/subcontractor-bills/${b.name}`">{{
										b.name
									}}</DeskLink>
									<span class="ms-1.5"
										><StatusBadge :status="b.status" size="xs"
									/></span>
									<div class="text-[10px] text-ink-500 mt-0.5">
										{{ __("Subcontractor Bill {0}", [b.ra_no]) }} ·
										{{ fmtDate(b.date) }} · {{ b.work_order
										}}<span v-if="b.period">
											·
											{{
												__("days {0} to {1}", [
													fmtDate(b.period.from),
													fmtDate(b.period.to),
												])
											}}</span
										>
									</div>
								</div>
								<div v-if="money" class="text-end">
									<div class="tabular-nums text-ink-900">
										{{ fmtCurrency(b.net) }}
									</div>
									<div
										class="text-[10px]"
										:class="
											b.status === 'Draft'
												? 'text-ink-400'
												: b.outstanding > 0
												? 'text-warning-700'
												: 'text-success-700'
										"
									>
										{{
											b.status === "Draft"
												? __("not payable yet")
												: b.outstanding > 0
												? __("{0} still payable", [
														fmtCurrency(b.outstanding),
												  ])
												: __("paid in full")
										}}
									</div>
								</div>
							</div>
							<div
								v-for="pe in money ? b.payments : []"
								:key="pe.payment_entry"
								class="flex gap-3 text-[11px] text-ink-500 mt-1 ps-3 border-s-2 border-ink-100"
							>
								<span class="flex-1"
									>{{ __("Paid {0}", [fmtDate(pe.date)]) }}
									<span v-if="pe.mode_of_payment">
										· {{ pe.mode_of_payment }}</span
									>
									<span v-if="pe.reference_no">
										· {{ pe.reference_no }}</span
									></span
								>
								<span class="tabular-nums text-ink-700">{{
									fmtCurrency(pe.amount)
								}}</span>
							</div>
						</div>
						<p
							v-if="!row.bills.length"
							class="px-3 py-5 text-center text-xs text-ink-400"
						>
							{{ __("No bills yet.") }}
						</p>
					</div>
				</div>
			</div>
		</div>
	</Teleport>
</template>

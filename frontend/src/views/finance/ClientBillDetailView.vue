<script setup>
// One claim to the client (Progress Claim / RA Bill / Payment Application). Draft: quantities to
// date come from progress and can be changed. Submitted: what the client certified is entered line
// by line. Certified: the certified amount, less retention, becomes a draft invoice.
import { computed, ref, watch } from "vue";
import { RouterLink, useRouter } from "vue-router";
import ClaimCertifyModal from "@/components/client-bill/ClaimCertifyModal.vue";
import ClaimDialog from "@/components/client-bill/ClaimDialog.vue";
import ClaimSheetModal from "@/components/client-bill/ClaimSheetModal.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DeskPage from "@/components/desk/DeskPage.vue";
import { useConfirm } from "@/composables/useConfirm";
import { usePageTitle } from "@/composables/usePageTitle";
import { createDataAdapter } from "@/data/adapters";
import {
	createInvoiceFromClientBill,
	getClientBill,
	reopenClientBill,
	submitClientBill,
	updateClientBill,
	withdrawClientBill,
} from "@/data/clientBillApi";
import { showToast } from "@/utils/appToast";
import { fromInput, isPercent, qtyText, showQty, toInput } from "@/utils/clientClaim";
import { fmtDate, fmtINR, fmtNumber } from "@/utils/format";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

const props = defineProps({ id: { type: String, required: true } });
const router = useRouter();
const adapter = createDataAdapter();
const confirmDialog = useConfirm();

const claim = ref(null);
const loadError = ref("");
const error = ref("");
const busy = ref(false);
// Bumped after every save, so a field shows the stored figure again when a change was refused.
const saved = ref(0);

watch(
	() => props.id,
	async (id) => {
		claim.value = null;
		loadError.value = error.value = "";
		try {
			claim.value = await getClientBill(id);
		} catch (err) {
			loadError.value = err.message;
		}
	},
	{ immediate: true },
);
const bill = computed(() => claim.value?.doc);
const can = computed(() => claim.value?.can || {});
const certified = computed(() => bill.value?.status === "Certified");
const title = computed(() =>
	claim.value ? `${__(claim.value.label)} ${bill.value.claim_no}` : "",
);
usePageTitle(title);

/** Run a step that answers with the claim, and show why when it is refused. */
async function run(step) {
	busy.value = true;
	error.value = "";
	try {
		claim.value = await step();
		return true;
	} catch (err) {
		error.value = err.message;
		return false;
	} finally {
		busy.value = false;
		saved.value += 1;
	}
}
const change = (values) => run(() => updateClientBill(props.id, values));
const setHeader = (field, value) => change({ header: { [field]: value } });
const setLine = (line, values) => change({ line: { code: line.code, ...values } });
function setClaimed(line, value) {
	if (value === "" || !Number.isFinite(Number(value))) return (saved.value += 1);
	if (Number(value) === toInput(line, line.claimed_qty_to_date)) return;
	setLine(line, { claimed_qty_to_date: fromInput(line, value) });
}

const byMargin = (l) => l.price_source === "Margin";
const anyByMargin = computed(() => bill.value.lines.some(byMargin));
const isOver = (l) => l.contract_qty > 0 && l.claimed_qty_to_date > l.contract_qty + 1e-6;
const offers = computed(() => [
	...new Map(
		bill.value.lines
			.filter((l) => l.price_source === "Offer")
			.map((l) => [l.offer, { name: l.offer, isQuotation: l.offer_type === "Quotation" }]),
	).values(),
]);
const sheetOf = (l) => bill.value.measurements.filter((m) => m.code === l.code);
const dimensions = (m) =>
	[m.nos, m.length, m.breadth, m.depth].filter((v) => v !== "" && v != null).join(" × ");

const sheetFor = ref(null);
async function saveSheet(rows) {
	const line = sheetFor.value;
	if (await change({ line: { code: line.code }, sheet: rows })) sheetFor.value = null;
	else showToast(error.value, "error");
}
const adding = ref(false);
const picked = ref([]);
async function addLines() {
	if (await change({ add: picked.value })) {
		adding.value = false;
		picked.value = [];
	}
}
const certifying = ref(false);
function onCertified(res) {
	claim.value = res;
	certifying.value = false;
}

async function submit() {
	const ok = await confirmDialog({
		title: __("Submit to the client?"),
		message: __(
			"The quantities are locked. You can withdraw it until the client's certificate is recorded.",
		),
		confirmLabel: __("Submit"),
	});
	if (ok) run(() => submitClientBill(props.id));
}
async function reopen() {
	const ok = await confirmDialog({
		title: __("Undo the certificate?"),
		message: __(
			"The certified quantities and reasons are cleared, and the claim goes back to Submitted.",
		),
		confirmLabel: __("Undo certificate"),
		destructive: true,
	});
	if (ok) run(() => reopenClientBill(props.id));
}
async function remove() {
	const ok = await confirmDialog({
		title: __("Delete this draft?"),
		message: __("Progress and measurements are not touched."),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await adapter.remove("Client Bill", props.id);
		router.push("/client-bills");
	} catch (err) {
		error.value = parseFrappeError(err).summary ?? __("That did not work.");
	}
}
async function raiseInvoice() {
	busy.value = true;
	error.value = "";
	try {
		const { invoice } = await createInvoiceFromClientBill(props.id);
		router.push(`/project-finance/invoices/${invoice}`);
	} catch (err) {
		error.value = err.message;
	} finally {
		busy.value = false;
	}
}

const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Project Finance"), to: "/project-finance" },
	{ label: __("Client Claims"), to: "/client-bills" },
	{ label: props.id },
]);
const cards = computed(() => {
	const b = bill.value;
	const cut = certified.value ? b.gross - b.certified_gross : 0;
	return [
		{ label: __("Claimed this period"), value: fmtINR(b.gross) },
		{
			label: __("Certified this period"),
			value: certified.value ? fmtINR(b.certified_gross) : "—",
			note: cut > 0.005 ? __("{0} less than claimed", [fmtINR(cut)]) : "",
		},
		...(b.stage_share_percent
			? [
					{
						label: __("Payment stages {0}%", [fmtNumber(b.stage_share_percent)]),
						value: `− ${fmtINR(
							certified.value ? b.certified_stage_deduction : b.stage_deduction,
						)}`,
						note: __("billed separately"),
					},
				]
			: []),
		{
			label: __("Retention {0}%", [fmtNumber(b.retention_percent)]),
			value: `− ${fmtINR(certified.value ? b.certified_retention : b.retention_amount)}`,
		},
		{
			label: certified.value
				? __("To invoice, before tax")
				: __("Payable if certified in full"),
			value: fmtINR(certified.value ? b.certified_net : b.net_claimable),
			invoice: claim.value.invoice,
		},
	];
});
const plainBtn =
	"text-xs px-2.5 py-1 border border-ink-200 rounded-md bg-white hover:bg-ink-50 text-ink-700";
</script>

<template>
	<div v-if="!claim" class="px-6 py-12 text-center text-sm text-ink-500">
		<template v-if="loadError">
			{{ loadError }}
			<div class="mt-2">
				<DeskLink to="/client-bills">{{ __("Back to Client Claims") }}</DeskLink>
			</div>
		</template>
		<template v-else>{{ __("Loading…") }}</template>
	</div>

	<DeskPage
		v-else
		:title="title"
		:subtitle="`${bill.name} · ${bill.customer_name || __('No client on the project')}`"
		:status="claim.state"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<RouterLink :to="`/client-bills/${id}/print`" :class="plainBtn">{{
				__("Print / PDF")
			}}</RouterLink>
			<button
				v-if="can.delete"
				type="button"
				class="text-xs px-2.5 py-1 border border-danger-200 rounded-md bg-white hover:bg-danger-50 text-danger-700"
				:disabled="busy"
				@click="remove"
			>
				{{ __("Delete") }}
			</button>
			<button
				v-if="can.certify"
				type="button"
				:class="plainBtn"
				:disabled="busy"
				@click="run(() => withdrawClientBill(id))"
			>
				{{ __("Withdraw") }}
			</button>
			<button
				v-if="can.reopen"
				type="button"
				:class="plainBtn"
				:disabled="busy"
				@click="reopen"
			>
				{{ __("Undo certificate") }}
			</button>
			<button
				v-if="can.edit"
				type="button"
				class="desk-save-btn"
				data-test="claim-submit"
				:disabled="busy"
				@click="submit"
			>
				{{ __("Submit") }}
			</button>
			<button
				v-if="can.certify"
				type="button"
				class="desk-save-btn"
				data-test="claim-certify"
				:disabled="busy"
				@click="certifying = true"
			>
				{{ __("Record certificate") }}
			</button>
			<button
				v-if="can.invoice"
				type="button"
				class="desk-save-btn"
				data-test="claim-invoice"
				:disabled="busy"
				@click="raiseInvoice"
			>
				{{ __("Create invoice") }}
			</button>
		</template>

		<p
			v-if="error"
			class="bg-danger-50 border border-danger-200 rounded-md px-3 py-2 mb-3 text-xs text-danger-700"
			role="alert"
		>
			{{ error }}
		</p>

		<div
			class="grid grid-cols-2 gap-2 mb-3"
			:class="cards.length > 4 ? 'md:grid-cols-5' : 'md:grid-cols-4'"
		>
			<div
				v-for="c in cards"
				:key="c.label"
				class="bg-white border border-ink-200 rounded-md px-3 py-2"
			>
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ c.label }}
				</div>
				<div class="text-sm font-semibold text-ink-900 tabular-nums">{{ c.value }}</div>
				<div v-if="c.note" class="text-[10px] text-warning-700">{{ c.note }}</div>
				<div v-if="c.invoice" class="text-[10px] text-ink-500">
					{{ __("Invoice") }}
					<DeskLink :to="`/project-finance/invoices/${c.invoice}`">{{
						c.invoice
					}}</DeskLink>
				</div>
			</div>
		</div>

		<div
			class="border border-ink-200 rounded-lg px-4 py-3 mb-3 grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3"
		>
			<DeskField :label="__('Project')">
				<RouterLink
					:to="`/projects/${bill.project}#billing`"
					class="text-sm text-brand-700 hover:underline block py-1"
					>{{ claim.project_name }}</RouterLink
				>
			</DeskField>
			<template v-if="can.edit">
				<DeskField :label="__('Period from')">
					<input
						:key="`from-${saved}`"
						type="date"
						class="desk-input"
						:value="bill.period_from"
						:aria-label="__('Period from')"
						@change="setHeader('period_from', $event.target.value)"
					/>
				</DeskField>
				<DeskField :label="__('Work done up to')">
					<input
						:key="`to-${saved}`"
						type="date"
						class="desk-input"
						:value="bill.period_to"
						:aria-label="__('Work done up to')"
						@change="setHeader('period_to', $event.target.value)"
					/>
				</DeskField>
				<DeskField :label="__('Retention %')">
					<input
						:key="`ret-${saved}`"
						type="number"
						min="0"
						max="100"
						step="any"
						class="desk-input"
						:value="bill.retention_percent"
						:aria-label="__('Retention %')"
						@change="setHeader('retention_percent', $event.target.value)"
					/>
				</DeskField>
			</template>
			<template v-else>
				<DeskField :label="__('Period')">
					<div class="text-sm text-ink-900 py-1">
						{{
							bill.period_from
								? __("{0} to {1}", [
										fmtDate(bill.period_from),
										fmtDate(bill.period_to),
									])
								: __("Up to {0}", [fmtDate(bill.period_to)])
						}}
					</div>
				</DeskField>
				<DeskField :label="__('Client\'s certificate')">
					<div class="text-sm text-ink-900 py-1">
						{{
							certified
								? bill.certificate_ref || __("No reference")
								: __("Not received yet")
						}}
					</div>
				</DeskField>
				<DeskField :label="__('Certified on')">
					<div class="text-sm text-ink-900 py-1">
						{{ bill.certified_on ? fmtDate(bill.certified_on) : "—" }}
					</div>
				</DeskField>
			</template>
		</div>

		<!-- Where the prices come from. Ours only: cost and margin never print. -->
		<div
			v-if="can.edit && bill.lines.length"
			class="border border-ink-200 rounded-lg px-4 py-2.5 mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-ink-700"
			data-test="claim-prices"
		>
			<span v-if="offers.length">
				{{ __("Prices from") }}
				<template v-for="(o, i) in offers" :key="o.name"
					>{{ i ? ", " : ""
					}}<DeskLink :to="`/${o.isQuotation ? 'quotations' : 'tenders'}/${o.name}`">{{
						o.name
					}}</DeskLink></template
				>
			</span>
			<template v-if="anyByMargin">
				<label class="flex items-center gap-2">
					<span class="font-medium text-ink-900">{{ __("Overall margin") }}</span>
					<input
						:key="`margin-${saved}`"
						:value="bill.margin_percent"
						type="number"
						min="0"
						step="any"
						class="desk-input !w-20 text-end"
						data-test="overall-margin"
						@change="setHeader('margin_percent', $event.target.value)"
					/>
					<span>%</span>
				</label>
				<span class="text-ink-500">{{
					__(
						"Added to the estimate rate. Type a margin on a line to price it differently. The client does not see it.",
					)
				}}</span>
			</template>
		</div>

		<div class="bg-white border border-ink-200 rounded-lg overflow-x-auto">
			<table class="w-full text-xs" style="min-width: 940px" data-test="claim-lines">
				<thead
					class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px] border-b border-ink-200"
				>
					<tr>
						<th class="text-start px-3 py-2">{{ __("BOQ line") }}</th>
						<th class="text-end px-3 py-2">{{ __("Contract") }}</th>
						<th v-if="can.edit && anyByMargin" class="text-end px-3 py-2">
							{{ __("Cost + margin") }}
						</th>
						<th class="text-end px-3 py-2">{{ __("Rate") }}</th>
						<th class="text-end px-3 py-2">{{ __("Certified before") }}</th>
						<th class="text-end px-3 py-2">{{ __("Done to date") }}</th>
						<th class="text-end px-3 py-2">{{ __("This period") }}</th>
						<th class="text-end px-3 py-2">{{ __("Claimed") }}</th>
						<th v-if="certified" class="text-end px-3 py-2">
							{{ __("Certified to date") }}
						</th>
						<th v-if="certified" class="text-end px-3 py-2">{{ __("Certified") }}</th>
						<th v-if="can.edit" class="w-8"></th>
					</tr>
				</thead>
				<tbody>
					<tr
						v-for="l in bill.lines"
						:key="l.code"
						class="border-b border-ink-100 last:border-b-0 align-top"
						:data-test="`claim-line-${l.code}`"
					>
						<td class="px-3 py-2" style="min-width: 240px">
							<div class="text-ink-900">{{ l.description }}</div>
							<div class="text-[10px] text-ink-500">
								<span class="font-mono">{{ l.code }}</span
								><template v-if="l.progress_source">
									· {{ __(l.progress_source) }}:
									{{ showQty(l, l.measured_qty_to_date) }}</template
								>
							</div>
							<div v-if="isOver(l)" class="text-[10px] text-danger-700">
								{{
									__(
										"Over the contract quantity. Get the extra approved as a scope change.",
									)
								}}
							</div>
							<div v-if="l.reason" class="text-[10px] text-warning-700">
								{{ __("Client: {0}", [l.reason]) }}
							</div>
							<button
								v-if="can.edit && !isPercent(l)"
								type="button"
								class="text-[10px] text-brand-700 hover:underline"
								@click="sheetFor = l"
							>
								{{
									sheetOf(l).length
										? __("Measurement sheet ({0})", [sheetOf(l).length])
										: __("Add measurement sheet")
								}}
							</button>
							<ul
								v-if="!can.edit && sheetOf(l).length"
								class="text-[10px] text-ink-500 mt-0.5"
							>
								<li v-for="m in sheetOf(l)" :key="m.name">
									{{ m.description }} {{ dimensions(m) }} =
									{{ qtyText(m.quantity) }}
								</li>
							</ul>
						</td>
						<td class="px-3 py-2 text-end tabular-nums text-ink-700 whitespace-nowrap">
							{{ qtyText(l.contract_qty) }} {{ __(l.uom || "") }}
						</td>
						<td
							v-if="can.edit && anyByMargin"
							class="px-3 py-2 text-end tabular-nums text-ink-500 whitespace-nowrap"
						>
							<template v-if="byMargin(l)">
								{{ fmtINR(l.cost_rate) }} +
								<input
									:key="`m-${saved}`"
									:value="
										l.own_margin ? Number(l.margin_percent.toFixed(2)) : ''
									"
									:placeholder="String(bill.margin_percent)"
									type="number"
									min="0"
									step="any"
									class="desk-input !w-16 text-end"
									:data-test="`margin-${l.code}`"
									:aria-label="__('Margin for {0}', [l.code])"
									@change="setLine(l, { margin_percent: $event.target.value })"
								/>
								%
							</template>
							<template v-else>{{
								l.price_source === "Offer"
									? __("As in {0}", [l.offer])
									: __("As certified before")
							}}</template>
						</td>
						<td class="px-3 py-2 text-end tabular-nums text-ink-700">
							<input
								v-if="can.edit && byMargin(l)"
								:key="`r-${saved}`"
								:value="l.rate"
								type="number"
								min="0"
								step="any"
								class="desk-input !w-24 text-end"
								:aria-label="__('Rate for {0}', [l.code])"
								@change="setLine(l, { rate: $event.target.value })"
							/>
							<template v-else>{{ fmtINR(l.rate) }}</template>
						</td>
						<td class="px-3 py-2 text-end tabular-nums text-ink-500">
							{{ showQty(l, l.previous_qty) }}
						</td>
						<td class="px-3 py-2 text-end tabular-nums text-ink-900 whitespace-nowrap">
							<template v-if="can.edit">
								<input
									:key="`q-${saved}`"
									:value="toInput(l, l.claimed_qty_to_date)"
									type="number"
									min="0"
									step="any"
									class="desk-input !w-24 text-end"
									:data-test="`done-${l.code}`"
									:aria-label="__('Done to date for {0}', [l.code])"
									@change="setClaimed(l, $event.target.value)"
								/>
								<select
									:value="l.valuation"
									class="desk-input !w-20 ms-1"
									:data-test="`valuation-${l.code}`"
									:aria-label="__('Claim {0} by quantity or percent', [l.code])"
									@change="setLine(l, { valuation: $event.target.value })"
								>
									<option value="Quantity">
										{{ __(l.uom || "Quantity") }}
									</option>
									<option value="Percent">%</option>
								</select>
							</template>
							<template v-else>{{ showQty(l, l.claimed_qty_to_date) }}</template>
						</td>
						<td
							class="px-3 py-2 text-end tabular-nums"
							:class="l.this_period_qty < 0 ? 'text-danger-700' : 'text-ink-900'"
						>
							{{ showQty(l, l.this_period_qty) }}
						</td>
						<td class="px-3 py-2 text-end tabular-nums text-ink-900 font-semibold">
							{{ fmtINR(l.this_period_amount) }}
						</td>
						<td
							v-if="certified"
							class="px-3 py-2 text-end tabular-nums"
							:class="l.reason ? 'text-warning-700' : 'text-ink-900'"
						>
							{{ showQty(l, l.certified_qty_to_date) }}
						</td>
						<td
							v-if="certified"
							class="px-3 py-2 text-end tabular-nums text-ink-900 font-semibold"
						>
							{{ fmtINR(l.certified_amount) }}
						</td>
						<td v-if="can.edit" class="px-2 py-2 text-end">
							<button
								type="button"
								class="text-ink-400 hover:text-danger-700"
								:aria-label="__('Remove {0}', [l.code])"
								@click="change({ remove: l.code })"
							>
								×
							</button>
						</td>
					</tr>
					<tr v-if="!bill.lines.length">
						<td colspan="11" class="px-3 py-8 text-center text-ink-500">
							{{
								__(
									"No progress is recorded on the estimate's lines yet. Add the lines you want to claim.",
								)
							}}
						</td>
					</tr>
				</tbody>
				<tfoot>
					<tr class="bg-ink-50 border-t border-ink-200 font-semibold text-ink-900">
						<td class="px-3 py-2" :colspan="can.edit && anyByMargin ? 7 : 6">
							{{ __("Total this period") }}
						</td>
						<td class="px-3 py-2 text-end tabular-nums" data-test="claim-gross">
							{{ fmtINR(bill.gross) }}
						</td>
						<td v-if="certified"></td>
						<td v-if="certified" class="px-3 py-2 text-end tabular-nums">
							{{ fmtINR(bill.certified_gross) }}
						</td>
						<td v-if="can.edit"></td>
					</tr>
				</tfoot>
			</table>
		</div>
		<button
			v-if="claim.addable.length"
			type="button"
			class="mt-2"
			:class="plainBtn"
			data-test="claim-add-lines"
			@click="adding = true"
		>
			{{ __("+ Add BOQ lines") }}
		</button>

		<DeskField
			v-if="can.edit || bill.remarks"
			:label="__('Remarks')"
			class="mt-4 max-w-xl"
			:hint="can.edit ? __('Printed on the claim.') : ''"
		>
			<textarea
				v-if="can.edit"
				:value="bill.remarks"
				rows="2"
				class="desk-input"
				:aria-label="__('Remarks')"
				@change="setHeader('remarks', $event.target.value)"
			></textarea>
			<div v-else class="text-sm text-ink-900 whitespace-pre-line">{{ bill.remarks }}</div>
		</DeskField>

		<ClaimDialog v-if="adding" :title="__('Add BOQ lines')" @close="adding = false">
			<label
				v-for="i in claim.addable"
				:key="i.code"
				class="flex items-start gap-2 py-2 border-b border-ink-100 last:border-b-0 text-sm cursor-pointer"
			>
				<input
					v-model="picked"
					type="checkbox"
					:value="i.code"
					class="accent-brand-600 mt-1"
				/>
				<span class="flex-1"
					><span class="font-mono text-xs text-ink-500">{{ i.code }}</span>
					{{ i.description }}</span
				>
				<span class="text-xs text-ink-500 whitespace-nowrap"
					>{{ qtyText(i.qty) }} {{ __(i.uom || "") }}</span
				>
			</label>
			<template #action>
				<button
					type="button"
					class="desk-save-btn"
					:disabled="!picked.length || busy"
					@click="addLines"
				>
					{{ __("Add {0}", [picked.length || ""]) }}
				</button>
			</template>
		</ClaimDialog>
		<ClaimSheetModal
			v-if="sheetFor"
			:line="sheetFor"
			:rows="sheetOf(sheetFor)"
			:saving="busy"
			@close="sheetFor = null"
			@save="saveSheet"
		/>
		<ClaimCertifyModal
			v-if="certifying"
			:bill="bill"
			@close="certifying = false"
			@done="onCertified"
		/>
	</DeskPage>
</template>

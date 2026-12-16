<script setup>
// Tender detail — header, summary cards, items and actions.
//
// A tender is a draft until it is marked submitted; it may then sit Under Evaluation before it
// is Awarded or not. Only a draft can be edited: once submitted, the bid is what was sent, and
// re-pricing means copying it (api.tender, which also enforces all of this).

import { computed, shallowRef, watch } from "vue";
import { RouterLink, useRouter } from "vue-router";
import { useDataStore } from "@/stores";
import { createDataAdapter } from "@/data/adapters";
import { useConfirm } from "@/composables/useConfirm";
import { showToast } from "@/utils/appToast";
import { parseFrappeError } from "@/utils/frappeError";
import { fmtCurrency, fmtDate } from "@/utils/format";
import { toDateInputValue } from "@/utils/dateInput";
import { useUserNames } from "@/composables/useUserNames";
import { __ } from "@/utils/translate";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import UserAvatar from "@/components/UserAvatar.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import TenderSections from "@/components/TenderSections.vue";
import OfferPaymentTerms from "@/components/OfferPaymentTerms.vue";
import { copyTender, setTenderStatus } from "@/data/tenderApi";
import { usePageTitle } from "@/composables/usePageTitle";

// Users show by full name, never by their email id.
const { userName } = useUserNames();

const props = defineProps({ id: { type: String, required: true } });

const router = useRouter();
const confirmDialog = useConfirm();
const adapter = createDataAdapter(useDataStore());
// Re-read when the id changes: "Copy & re-price" opens the copy on this same page.
const resource = shallowRef(null);
watch(
	() => props.id,
	(id) => {
		resource.value = adapter.read("BuildSuite Tenders", id);
	},
	{ immediate: true }
);
const doc = computed(() => resource.value?.doc || null);
usePageTitle(() => doc.value?.title);
// `doc` is null while the fetch is in flight too, so the empty state has to wait for it.
const loading = computed(() => !!(resource.value?.loading ?? resource.value?.get?.loading));

const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Sales"), to: "/sales" },
	{ label: __("Tenders"), to: "/tenders" },
	{ label: doc.value?.title || props.id },
]);

const subtitle = computed(() =>
	[props.id, doc.value?.issuing_body, doc.value?.tender_reference].filter(Boolean).join(" · ")
);

// The totals are stored on the tender, set by calculate_items() on every save — read them
// rather than re-deriving them here, so the page and the list can never disagree.
const rows = computed(() => doc.value?.buildsuite_tenders_items || []);
const taxable = computed(() => Number(doc.value?.bid_before_tax) || 0);
const total = computed(() => Number(doc.value?.bid_value) || 0);
const cost = computed(() => Number(doc.value?.subtotal) || 0);
const margin = computed(() => Number(doc.value?.margin_amount) || 0);
const tax = computed(() => Number(doc.value?.tax_amount) || 0);
const pbg = computed(() => Number(doc.value?.performance_guarantee_percent) || 0);

const status = computed(() => doc.value?.status || "Draft");
const isDraft = computed(() => status.value === "Draft");

const TODAY = toDateInputValue(new Date());
// Only a draft can miss its deadline: a submitted bid made it in time.
const deadlineGone = computed(
	() =>
		isDraft.value && !!doc.value?.submission_deadline && doc.value.submission_deadline < TODAY
);

// Saved as each change is made — there is no Save button on this page.
async function persist(values) {
	try {
		await adapter.update("BuildSuite Tenders", props.id, values);
		await resource.value?.reload?.();
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to update tender"), "error");
	}
}

function persistSections(field, rows) {
	return persist({ [field]: rows });
}

// --- lifecycle -------------------------------------------------------------------------------
async function move(next) {
	try {
		await setTenderStatus(props.id, next);
		await resource.value?.reload?.();
	} catch (err) {
		showToast(err.message || __("Failed to update tender"), "error");
	}
}

async function markSubmitted() {
	const lines = [
		__("{0} — {1} to {2}.", [
			props.id,
			fmtCurrency(total.value),
			doc.value?.issuing_body || "",
		]),
	];
	if (Number(doc.value?.emd_amount))
		lines.push(
			__("Earnest money of {0} is lodged against it.", [fmtCurrency(doc.value.emd_amount)])
		);
	lines.push(__("Once submitted the lines are frozen. Re-pricing means copying the bid."));
	const ok = await confirmDialog({
		title: __("Submit this tender"),
		message: lines.join("\n\n"),
		confirmLabel: __("Mark submitted"),
	});
	if (ok) await move("Submitted");
}

async function reprice() {
	try {
		const { name } = await copyTender(props.id);
		router.push(`/tenders/${name}`);
	} catch (err) {
		showToast(err.message || __("Failed to copy tender"), "error");
	}
}

async function onDelete() {
	const ok = await confirmDialog({
		title: __("Delete tender"),
		message: __('Delete "{0}"? This cannot be undone.', [doc.value?.title || props.id]),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await adapter.remove("BuildSuite Tenders", props.id);
		router.push("/tenders");
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to delete tender"), "error");
	}
}
</script>

<template>
	<div v-if="!doc" class="px-6 py-12 text-center text-ink-500">
		<div v-if="loading" class="text-sm">{{ __("Loading tender…") }}</div>
		<template v-else>
			<div class="text-sm">
				{{ __("Tender") }} <span class="font-mono">{{ id }}</span> {{ __("not found.") }}
			</div>
			<DeskLink to="/tenders" class="text-sm mt-2 inline-block">{{
				__("← Back to tenders")
			}}</DeskLink>
		</template>
	</div>

	<DeskPage
		v-else
		:title="doc?.title || id"
		:subtitle="subtitle"
		:status="status"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<RouterLink
				:to="`/tenders/${id}/print`"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
			>
				{{ __("Print / PDF") }}
			</RouterLink>
			<RouterLink
				v-if="isDraft"
				:to="`/tenders/${id}/edit`"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
			>
				{{ __("Edit") }}
			</RouterLink>
			<button v-if="isDraft" type="button" class="desk-save-btn" @click="markSubmitted">
				{{ __("Mark submitted") }}
			</button>
			<button
				v-if="status === 'Submitted'"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
				@click="move('Under Evaluation')"
			>
				{{ __("Under evaluation") }}
			</button>
			<button
				v-if="['Submitted', 'Under Evaluation'].includes(status)"
				type="button"
				class="desk-save-btn"
				@click="move('Awarded')"
			>
				{{ __("Awarded") }}
			</button>
			<button
				v-if="['Submitted', 'Under Evaluation'].includes(status)"
				type="button"
				class="text-xs px-2.5 py-1 border border-danger-200 bg-white hover:bg-danger-50 text-danger-700"
				style="border-radius: 6px"
				@click="move('Rejected')"
			>
				{{ __("Not awarded") }}
			</button>
			<button
				v-if="!isDraft"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
				@click="reprice"
			>
				{{ __("Copy & re-price") }}
			</button>
			<button
				v-if="status !== 'Awarded'"
				type="button"
				class="text-xs px-2.5 py-1 border border-danger-200 bg-white hover:bg-danger-50 text-danger-700"
				style="border-radius: 6px"
				@click="onDelete"
			>
				{{ __("Delete") }}
			</button>
		</template>

		<!-- Won: the project is created from the estimate, not from here. -->
		<div
			v-if="status === 'Awarded' && !doc.project"
			class="bg-info-50 border border-info-200 px-3 py-2.5 mb-3 flex items-center justify-between gap-3"
			style="border-radius: 6px"
		>
			<div class="text-xs text-ink-900 leading-relaxed">
				<template v-if="!doc.source_boq">{{
					__(
						"Won. This tender was not priced from an estimate, so make an estimate for the job and create the project from it."
					)
				}}</template>
				<template v-else>{{
					__(
						"Won. Create the project from the estimate. Its groups become work packages and its lines tasks, and this tender's price comes with it."
					)
				}}</template>
			</div>
			<RouterLink
				v-if="doc.source_boq"
				:to="`/boq/${doc.source_boq}`"
				class="desk-save-btn text-xs shrink-0"
				>{{ __("Open the estimate") }}</RouterLink
			>
		</div>

		<!-- The deadline gets the loudest banner on the page, because missing it is the one
		     failure here that cannot be recovered from. -->
		<div
			v-if="deadlineGone"
			class="bg-danger-50 border border-danger-200 px-3 py-2.5 mb-3"
			style="border-radius: 2px"
		>
			<div class="text-xs text-ink-900 font-medium">
				{{
					__("The submission deadline passed on {0} and this is still a draft.", [
						fmtDate(doc.submission_deadline),
					])
				}}
			</div>
			<div class="text-[11px] text-ink-600">
				{{
					__(
						"Unlike a quotation past its validity, this cannot be chased — the bid can no longer be entered."
					)
				}}
			</div>
		</div>

		<div class="grid grid-cols-2 md:grid-cols-6 gap-2 mb-4">
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Deadline") }}
				</div>
				<div
					class="text-sm font-medium mt-0.5"
					:class="deadlineGone ? 'text-danger-700' : 'text-ink-900'"
				>
					{{ doc?.submission_deadline ? fmtDate(doc.submission_deadline) : "—" }}
				</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Envelope") }}
				</div>
				<div class="text-sm font-medium text-ink-900 mt-0.5">
					{{ doc?.envelope_structure ? __(doc.envelope_structure) : "—" }}
				</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Earnest money") }}
				</div>
				<div class="text-sm font-semibold text-ink-900 tabular-nums mt-0.5">
					{{ doc?.emd_amount ? fmtCurrency(doc.emd_amount) : "—" }}
				</div>
				<div
					v-if="doc?.emd_instrument"
					class="text-[10px] text-ink-500 truncate"
					:title="doc.emd_instrument"
				>
					{{ doc.emd_instrument }}
				</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Performance guarantee") }}
				</div>
				<div class="text-sm font-medium text-ink-900 tabular-nums mt-0.5">
					{{ pbg ? `${pbg}%` : "—" }}
				</div>
				<div v-if="pbg" class="text-[10px] text-ink-500">
					{{ __("{0} on award", [fmtCurrency((taxable * pbg) / 100)]) }}
				</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Bid value") }}
				</div>
				<div class="text-sm font-semibold text-ink-900 tabular-nums mt-0.5">
					{{ fmtCurrency(total) }}
				</div>
				<div class="text-[10px] text-ink-500">{{ __("incl. tax") }}</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Prepared by") }}
				</div>
				<div class="flex items-center gap-1.5 mt-0.5">
					<UserAvatar v-if="doc?.owner" :user-id="doc.owner" size="xs" />
					<span class="text-sm text-ink-900 truncate">{{
						userName(doc?.owner) || "—"
					}}</span>
				</div>
			</div>
		</div>

		<div
			v-if="doc?.portal || doc?.emd_valid_until || doc?.project || doc?.source_boq"
			class="text-xs text-ink-600 mb-4 flex flex-wrap items-center gap-x-4 gap-y-1"
		>
			<!-- Which estimate this was priced from: its rates are a copy, so naming the source and
			     its revision is the only way to check the price came from where you think. -->
			<span v-if="doc.source_boq">
				{{ __("Priced from") }}
				<DeskLink :to="`/boq/${doc.source_boq}`">{{ doc.source_boq }}</DeskLink>
				<span class="text-ink-500">{{
					__("R{0} · rates copied, not linked", [doc.source_boq_revision || 0])
				}}</span>
			</span>
			<span v-if="doc.portal"
				>{{ __("Portal:") }} <span class="text-ink-900">{{ doc.portal }}</span></span
			>
			<span v-if="doc.emd_valid_until">
				{{ __("EMD valid to") }}
				<span class="text-ink-900">{{ fmtDate(doc.emd_valid_until) }}</span>
			</span>
			<span v-if="doc.project">
				{{ __("Project:") }}
				<DeskLink :to="`/projects/${doc.project}`">{{ doc.project }}</DeskLink>
			</span>
		</div>

		<TenderSections
			v-if="isDraft || (doc?.preamble_sections || []).length"
			:sections="doc?.preamble_sections || []"
			:editable="isDraft"
			:title="__('Before the items')"
			class="mb-4"
			applicable-for="Tender"
			:empty-hint="__('Nothing ahead of the item table.')"
			:purpose-hint="
				__(
					'Optional — scope of work, preamble or method of measurement, printed above the priced schedule.'
				)
			"
			@update:sections="(v) => persistSections('preamble_sections', v)"
		/>

		<div class="text-xs text-ink-500 mb-2">
			{{
				rows.length === 1 ? __("{0} line", [rows.length]) : __("{0} lines", [rows.length])
			}}
			<span v-if="!isDraft"> · {{ __("frozen, this bid has been submitted") }}</span>
		</div>

		<div class="border border-ink-200 overflow-x-auto" style="border-radius: 2px">
			<table class="w-full text-xs" style="min-width: 720px">
				<thead class="bg-ink-50 text-[10px] uppercase tracking-wider text-ink-500">
					<tr>
						<th class="text-start font-medium px-3 py-2.5 w-24">{{ __("Source") }}</th>
						<th class="text-start font-medium px-3 py-2.5">{{ __("Description") }}</th>
						<th class="text-start font-medium px-3 py-2.5 w-20">{{ __("Unit") }}</th>
						<th class="text-end font-medium px-3 py-2.5 w-20">{{ __("Qty") }}</th>
						<th class="text-end font-medium px-3 py-2.5 w-28">{{ __("Rate") }}</th>
						<th class="text-end font-medium px-3 py-2.5 w-28">
							{{ __("Sell rate") }}
							<div class="normal-case tracking-normal text-ink-400 font-normal">
								{{ __("+{0}% margin", [Number(doc?.margin_percent) || 0]) }}
							</div>
						</th>
						<th class="text-end font-medium px-3 py-2.5 w-32">{{ __("Amount") }}</th>
					</tr>
				</thead>
				<tbody>
					<tr v-if="!rows.length">
						<td colspan="7" class="px-3 py-8 text-center text-ink-400">
							{{ __("No items on this tender.") }}
						</td>
					</tr>
					<tr v-for="r in rows" :key="r.name" class="border-t border-ink-100 align-top">
						<td class="px-3 py-3">
							<StatusBadge v-if="r.source" :status="r.source" size="xs" />
						</td>
						<td class="px-3 py-3 text-sm text-ink-900">
							{{ r.description }}
							<div v-if="r.source_ref" class="text-[10px] text-ink-500 font-mono">
								{{ r.source_ref }}
							</div>
						</td>
						<td class="px-3 py-3 text-ink-600">{{ r.unit || "—" }}</td>
						<td class="px-3 py-3 text-end tabular-nums">{{ r.qty }}</td>
						<td class="px-3 py-3 text-end tabular-nums">
							{{ fmtCurrency(r.rate) }}
						</td>
						<td class="px-3 py-3 text-end tabular-nums">
							{{ fmtCurrency(r.sell_rate) }}
						</td>
						<td class="px-3 py-3 text-end tabular-nums font-medium text-ink-900">
							{{ fmtCurrency(r.amount) }}
							<div class="text-[10px] text-ink-400 font-normal">
								{{
									__("cost {0}", [
										fmtCurrency((Number(r.qty) || 0) * (Number(r.rate) || 0)),
									])
								}}
							</div>
						</td>
					</tr>
				</tbody>
				<tfoot v-if="rows.length" class="bg-ink-50 border-t border-ink-200">
					<tr>
						<td
							colspan="6"
							class="px-3 pt-3 text-end text-[10px] uppercase tracking-wider text-ink-600 font-medium"
						>
							{{ __("Price before tax") }}
						</td>
						<td
							class="px-3 pt-3 text-end text-sm font-semibold text-ink-900 tabular-nums"
						>
							{{ fmtCurrency(taxable) }}
						</td>
					</tr>
					<tr>
						<td
							colspan="7"
							class="px-3 pb-3 pt-1 text-end text-[10px] uppercase tracking-wider text-ink-500"
						>
							{{
								__("of which cost {0} · margin {1}", [
									fmtCurrency(cost),
									fmtCurrency(margin),
								])
							}}
						</td>
					</tr>
				</tfoot>
			</table>
		</div>

		<OfferPaymentTerms
			v-if="doc"
			:doc="doc"
			kind="Tender"
			:base="taxable"
			class="mt-4"
			:class="isDraft ? '' : 'opacity-70'"
			:inert="!isDraft"
			@save="persist"
		/>

		<div class="grid grid-cols-1 lg:grid-cols-3 gap-4 mt-4">
			<TenderSections
				:sections="doc?.terms_sections || []"
				:editable="isDraft"
				class="lg:col-span-2"
				applicable-for="Tender"
				:title="__('Terms & conditions')"
				:empty-hint="__('No terms sections yet.')"
				:purpose-hint="
					__(
						'A tender usually carries several — general conditions, payment, eligibility, defect liability.'
					)
				"
				@update:sections="(v) => persistSections('terms_sections', v)"
			/>

			<div class="border border-ink-200 bg-white self-start" style="border-radius: 2px">
				<div
					class="px-3 py-2 bg-gradient-to-r from-brand-50 to-white border-b border-ink-100 text-[10px] uppercase tracking-wider text-ink-500 font-medium"
				>
					{{ __("Pricing") }}
				</div>
				<dl class="px-3 py-2 text-xs">
					<div class="flex justify-between py-1">
						<dt class="text-ink-600">{{ __("Subtotal") }}</dt>
						<dd class="tabular-nums text-ink-900">{{ fmtCurrency(cost) }}</dd>
					</div>
					<div class="flex justify-between py-1">
						<dt class="text-ink-600">
							{{ __("Margin {0}%", [Number(doc?.margin_percent) || 0]) }}
						</dt>
						<dd class="tabular-nums text-ink-900">{{ fmtCurrency(margin) }}</dd>
					</div>
					<div class="flex justify-between py-1 border-t border-ink-100 mt-1 pt-2">
						<dt class="text-ink-600">{{ __("Bid before tax") }}</dt>
						<dd class="tabular-nums text-ink-900">{{ fmtCurrency(taxable) }}</dd>
					</div>
					<div class="flex justify-between py-1">
						<dt class="text-ink-600">
							{{ __("Tax {0}%", [Number(doc?.tax_percent) || 0]) }}
						</dt>
						<dd class="tabular-nums text-ink-900">{{ fmtCurrency(tax) }}</dd>
					</div>
					<div
						class="flex justify-between border-t border-ink-200 mt-1 pt-2 font-semibold"
					>
						<dt class="text-ink-900">{{ __("Total") }}</dt>
						<dd class="tabular-nums text-ink-900">{{ fmtCurrency(total) }}</dd>
					</div>
				</dl>
			</div>
		</div>
		<div
			v-if="doc.notes"
			class="mt-4 bg-ink-50 border border-ink-200 px-4 py-3"
			style="border-radius: 2px"
		>
			<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1">
				{{ __("Internal note — not printed") }}
			</div>
			<p class="text-sm text-ink-700 whitespace-pre-line">{{ doc.notes }}</p>
		</div>
	</DeskPage>
</template>

<script setup>
// Subcontractor Manpower Entry detail.
// Draft: Edit · Submit · Delete. Submitted: Cancel (PM / QS, and only while no row is in a
// Measurement Book). Cancelled: Amend · Delete. Which buttons show comes from the server
// (`actions`), which knows who filed the entry and who manages manpower.

import { computed, onMounted, ref, watch } from "vue";
import { RouterLink, useRouter } from "vue-router";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import UserAvatar from "@/components/UserAvatar.vue";
import { useConfirm } from "@/composables/useConfirm";
import {
	amendManpowerEntry,
	cancelManpowerEntry,
	deleteManpowerEntry,
	getManpowerEntry,
	submitManpowerEntry,
} from "@/data/subcontractorManpowerApi";
import { fmtDate } from "@/utils/format";
import { fmtQty, rowManDays } from "@/utils/subconManpower";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

const props = defineProps({ id: { type: String, required: true } });
const router = useRouter();
const confirmDialog = useConfirm();

const e = ref(null);
const loading = ref(true);
const busy = ref(false);
const errors = ref([]);

async function load() {
	loading.value = true;
	try {
		e.value = await getManpowerEntry(props.id);
	} catch (err) {
		e.value = null;
		showToast(err.message, "error");
	} finally {
		loading.value = false;
	}
}
onMounted(load);
watch(() => props.id, load);

const fullDay = computed(() => e.value?.full_day_hours || e.value?.full_day_hours_now || 8);
const manDays = computed(() =>
	(e.value?.rows || []).reduce((a, r) => a + rowManDays(r, fullDay.value), 0)
);
const isManDay = computed(() => e.value?.billing_basis === "Man-day");

async function run(fn, done) {
	busy.value = true;
	errors.value = [];
	try {
		const out = await fn();
		if (done) done(out);
		else e.value = out;
	} catch (err) {
		errors.value = err.message.split(/<br\s*\/?>/i).filter(Boolean);
	} finally {
		busy.value = false;
	}
}
const onSubmit = () => run(() => submitManpowerEntry(e.value.name));
async function onCancel() {
	const ok = await confirmDialog({
		title: __("Cancel {0}?", [e.value.name]),
		message: __(
			"The count stops counting toward the bill check and can't be measured. Amend it into a corrected draft afterwards."
		),
		confirmLabel: __("Cancel entry"),
		destructive: true,
	});
	if (ok) run(() => cancelManpowerEntry(e.value.name));
}
const onAmend = () =>
	run(
		() => amendManpowerEntry(e.value.name),
		(copy) => router.push(`/subcontractor-manpower/${copy.name}/edit`)
	);
async function onDelete() {
	const ok = await confirmDialog({
		title: __("Delete {0}?", [e.value.name]),
		message: __("This can't be undone."),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (ok)
		run(
			() => deleteManpowerEntry(e.value.name),
			() => router.push("/subcontractor-manpower")
		);
}

const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Subcontract"), to: "/subcontract" },
	{ label: __("Subcontractor Manpower"), to: "/subcontractor-manpower" },
	{ label: e.value?.name || props.id },
]);
const btn = "text-xs px-2.5 py-1 border font-medium";
</script>

<template>
	<div v-if="loading" class="text-xs text-ink-400 py-16 text-center">{{ __("Loading…") }}</div>
	<DeskPage
		v-else-if="e"
		:title="e.subcontractor_name || e.name"
		:subtitle="`${e.name} · ${fmtDate(e.date)} · ${__('{0} shift', [__(e.shift)])}`"
		:breadcrumbs="breadcrumbs"
		:status="e.status"
	>
		<template #actions>
			<RouterLink
				v-if="e.actions.edit"
				:to="`/subcontractor-manpower/${e.name}/edit`"
				:class="btn + ' border-ink-200 bg-white hover:bg-ink-50 text-ink-700'"
				style="border-radius: 6px"
				>{{ __("Edit") }}</RouterLink
			>
			<button
				v-if="e.actions.delete"
				type="button"
				:disabled="busy"
				:class="btn + ' border-danger-200 bg-white hover:bg-danger-50 text-danger-700'"
				style="border-radius: 6px"
				@click="onDelete"
			>
				{{ __("Delete") }}
			</button>
			<button
				v-if="e.actions.cancel"
				type="button"
				:disabled="busy"
				:class="
					btn + ' border-warning-300 bg-warning-50 hover:bg-warning-100 text-warning-700'
				"
				style="border-radius: 6px"
				@click="onCancel"
			>
				{{ __("Cancel") }}
			</button>
			<button
				v-if="e.actions.amend"
				type="button"
				:disabled="busy"
				:class="btn + ' border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700'"
				style="border-radius: 6px"
				@click="onAmend"
			>
				{{ __("Amend") }}
			</button>
			<button
				v-if="e.actions.submit"
				type="button"
				:disabled="busy"
				:class="btn + ' border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700'"
				style="border-radius: 6px"
				@click="onSubmit"
			>
				{{ __("Submit") }}
			</button>
		</template>

		<div
			v-if="errors.length"
			class="mb-4 px-4 py-3 bg-danger-50 border border-danger-200 rounded-md space-y-1"
		>
			<p v-for="(m, i) in errors" :key="i" class="text-xs text-danger-700">{{ m }}</p>
		</div>
		<div
			v-if="e.filed_late"
			class="mb-4 px-4 py-2.5 bg-warning-50 border border-warning-200 rounded-md text-xs text-warning-800"
		>
			{{
				__(
					"Filed {0} days after the day it records. Counts filed late are the ones a subcontractor disputes: check the remarks.",
					[e.days_late]
				)
			}}
		</div>
		<div v-if="e.amended_from" class="mb-4 text-xs text-ink-500">
			{{ __("Amended from") }}
			<RouterLink
				:to="`/subcontractor-manpower/${e.amended_from}`"
				class="text-brand-700 hover:underline"
				>{{ e.amended_from }}</RouterLink
			>
		</div>

		<div class="grid grid-cols-2 md:grid-cols-5 gap-2 mb-4">
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Project") }}
				</div>
				<div class="text-sm text-ink-900 mt-0.5 truncate">
					{{ e.project_name || e.project }}
				</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Work order") }}
				</div>
				<div class="text-sm mt-0.5">
					<DeskLink :to="`/subcontractor-work-orders/${e.work_order}`">{{
						e.work_order
					}}</DeskLink>
				</div>
				<div class="text-[10px] text-ink-500">{{ __(e.billing_basis) }}</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("People") }}
				</div>
				<div class="text-base font-semibold text-ink-900 tabular-nums mt-0.5">
					{{ e.total_headcount || 0 }}
				</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Man-days") }}
				</div>
				<div class="text-base font-semibold text-ink-900 tabular-nums mt-0.5">
					{{ fmtQty(manDays) }}
				</div>
				<div class="text-[10px] text-ink-500">
					{{
						e.full_day_hours
							? __("{0} h full day", [fullDay])
							: __("{0} h full day (until submitted)", [fullDay])
					}}
				</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Filed by") }}
				</div>
				<div class="flex items-center gap-1.5 mt-0.5">
					<UserAvatar :user-id="e.filed_by" :name="e.filed_by_name" size="xs" />
					<span class="text-sm text-ink-900 truncate">{{ e.filed_by_name }}</span>
				</div>
				<div v-if="e.submitted_on" class="text-[10px] text-ink-500">
					{{ __("Submitted {0}", [fmtDate(e.submitted_on.slice(0, 10))]) }}
				</div>
			</div>
		</div>

		<section class="bg-white border border-ink-200 rounded-lg overflow-x-auto">
			<div class="bg-ink-50 px-4 py-2 border-b border-ink-200">
				<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
					{{ __("By trade") }}
				</h3>
			</div>
			<table class="w-full text-xs">
				<thead class="text-ink-500 uppercase tracking-wider text-[10px]">
					<tr>
						<th class="text-left px-3 py-2">{{ __("Trade") }}</th>
						<th class="text-right px-3 py-2">{{ __("People") }}</th>
						<th class="text-right px-3 py-2">{{ __("OT hours") }}</th>
						<th class="text-right px-3 py-2">{{ __("Man-days") }}</th>
						<th class="text-left px-3 py-2">{{ __("Bills against") }}</th>
						<th class="text-left px-3 py-2">{{ __("Cost code") }}</th>
						<th class="text-left px-3 py-2">{{ __("Measurement Book") }}</th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="r in e.rows" :key="r.name" class="border-t border-ink-100">
						<td class="px-3 py-2 text-ink-900">{{ r.trade }}</td>
						<td class="px-3 py-2 text-right tabular-nums">{{ r.headcount }}</td>
						<td class="px-3 py-2 text-right tabular-nums text-ink-600">
							{{ r.overtime_hours || "—" }}
						</td>
						<td class="px-3 py-2 text-right tabular-nums font-medium text-ink-900">
							{{ fmtQty(rowManDays(r, fullDay)) }}
						</td>
						<td class="px-3 py-2">
							<span v-if="r.billable" class="text-ink-800">{{
								r.line_label || r.work_order_line || "—"
							}}</span>
							<span v-else class="text-ink-400">{{ __("Info only") }}</span>
						</td>
						<td class="px-3 py-2 text-[10px] text-ink-600">
							{{ r.cost_code_label || "—" }}
						</td>
						<td class="px-3 py-2">
							<DeskLink
								v-if="r.measurement_book"
								:to="`/measurement-books/${r.measurement_book}`"
								>{{ r.measurement_book }}</DeskLink
							>
							<span
								v-else-if="r.billable && e.docstatus === 1"
								class="text-warning-700"
								>{{ __("Not yet") }}</span
							>
							<span v-else class="text-ink-300">—</span>
						</td>
					</tr>
				</tbody>
			</table>
		</section>
		<p v-if="!isManDay" class="text-[11px] text-ink-500 mt-2">
			{{
				__(
					"This work order is paid on measured work, so these counts are a cross-check on the quantity billed, not a quantity of their own."
				)
			}}
		</p>
		<div v-if="e.remarks" class="mt-4 text-xs text-ink-700">
			<span class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mr-2">{{
				__("Remarks")
			}}</span
			>{{ e.remarks }}
		</div>
	</DeskPage>
	<div v-else class="max-w-3xl mx-auto px-6 py-16 text-center">
		<div class="text-ink-500">{{ __("Entry not found.") }}</div>
		<RouterLink
			to="/subcontractor-manpower"
			class="text-brand-700 hover:underline text-sm mt-2 inline-block"
			>{{ __("← Back to Subcontractor Manpower") }}</RouterLink
		>
	</div>
</template>

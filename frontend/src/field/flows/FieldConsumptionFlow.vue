<script setup>
// Material consumption (prototype SiteConsumptionFlow, S231/S493/S498/S499): the phone's name for
// the desktop's Material Issue (NewConsumptionView), the same record through the same endpoints
// (api.material_consumption). Four screens on one route:
//   - the list (/p/:projectId/consumption): the entries on this project the person may read
//     ("Mine" keeps their own), searched by id or item and filtered by state on the server; a row
//     opens the entry. The project home's tile opens it on Draft (?status=Draft), what it counts;
//   - the record view (:recordId): items, store, cost code, posting date and state, with the one
//     action bar (FieldRecordActions: Edit while a draft, Submit or the workflow's step, Cancel,
//     Delete);
//   - the form, new (?new=1) or editing a draft (:recordId?edit=1): an optional cost code, the day
//     the material was used (today or earlier), then items from the project's site store only,
//     each line showing In stock, Using now and Left after. A quantity follows its UOM's "Must be
//     Whole Number" rule (ERPNext refuses a fraction on save; the stepper keeps to it).
// Saving makes a DRAFT only; posting it is the action bar's job, so the permissions and the
// workflow are the desktop's. ERPNext refuses a post larger than the store holds.
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import FieldForm from "../components/FieldForm.vue";
import FieldRecordActions from "../components/FieldRecordActions.vue";
import FieldRecordList from "../components/FieldRecordList.vue";
import FieldStepper from "../components/FieldStepper.vue";
import FieldCostCodePicker from "../components/FieldCostCodePicker.vue";
import { projectName } from "../useProjectName";
import { usePagedList } from "../usePagedList";
import {
	getMaterialConsumption,
	getSiteStock,
	listMaterialConsumption,
	saveMaterialConsumption,
} from "@/data/materialConsumptionApi";
import { usePermissions } from "@/composables/usePermissions";
import { useStockEntryPurposes } from "@/composables/useStockEntryPurposes";
import { useSessionStore } from "@/stores/session";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	projectId: { type: String, required: true },
	recordId: { type: String, default: "" },
});
const router = useRouter();
const route = useRoute();
const session = useSessionStore();
const { canCreate } = usePermissions();
const { canCreatePurpose } = useStockEntryPurposes();

const canRecord = computed(
	() => canCreatePurpose("Material Issue") && canCreate("materialConsumption")
);
const mode = computed(() => {
	if (props.recordId) return route.query.edit === "1" ? "edit" : "view";
	return route.query.new === "1" && canRecord.value ? "new" : "list";
});
const formOpen = computed(() => mode.value === "new" || mode.value === "edit");
const projectLabel = computed(() => projectName(props.projectId) || props.projectId);
const listPath = computed(() => `/p/${encodeURIComponent(props.projectId)}/consumption`);
const recordPath = (name) => `${listPath.value}/${encodeURIComponent(name)}`;

const STATE = { 0: "Draft", 1: "Submitted", 2: "Cancelled" };
const STATE_PILL = {
	0: "bg-warning-50 text-warning-700",
	1: "bg-success-50 text-success-700",
	2: "bg-danger-50 text-danger-700",
};
// A site's approval workflow names the state; otherwise the document's own state.
const stateOf = (d) => __(d.workflow_state || STATE[d.docstatus] || "Draft");

// A quantity in a "Must be Whole Number" UOM is a whole number; any other keeps 3 decimals.
const roundQty = (v, whole) => {
	const n = Number(v) || 0;
	return whole ? Math.round(n) : Math.round(n * 1000) / 1000;
};
const qtyText = (it) => `${it.qty} ${it.uom || ""}`.trim();

// ---- the site store's stock ------------------------------------------------------
const storeName = ref("");
const stock = ref([]); // [{ item_code, item_name, available, uom, whole_number }]
const stockLoaded = ref(false);
const today = ref("");
let stockReq = 0;
async function loadStock() {
	const my = ++stockReq;
	stockLoaded.value = false;
	try {
		const res = await getSiteStock(props.projectId);
		if (my !== stockReq) return;
		storeName.value = res.warehouse || "";
		today.value = res.today || "";
		stock.value = (res.rows || []).filter((r) => Number(r.available) > 0);
	} catch (err) {
		if (my !== stockReq) return;
		stock.value = [];
		showToast(err.message, "error");
	} finally {
		if (my === stockReq) stockLoaded.value = true;
	}
}

const costCode = ref(null);
const postingDate = ref("");
const lines = ref([]); // { item_code, item_name, uom, whole_number, available, qty }
const added = computed(() => new Set(lines.value.map((l) => l.item_code)));
const search = ref("");
// Tapping the field lists everything with stock in the site store (A to Z); typing narrows the
// same list. It stays open after an item is added, so several can be picked in a row; it closes
// when the field is left.
const listOpen = ref(false);
let closeTimer = null;
function openList() {
	clearTimeout(closeTimer);
	listOpen.value = true;
}
function closeListSoon() {
	closeTimer = setTimeout(() => {
		listOpen.value = false;
	}, 150);
}
const label = (r) => r.item_name || r.item_code;
const inStock = computed(() =>
	stock.value
		.filter((r) => !added.value.has(r.item_code))
		.sort((a, b) => label(a).localeCompare(label(b)))
);
const results = computed(() => {
	const words = search.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
	if (!words.length) return inStock.value;
	return inStock.value.filter((r) => {
		const hay = `${r.item_name || ""} ${r.item_code}`.toLowerCase();
		return words.every((w) => hay.includes(w));
	});
});
const showList = computed(() => listOpen.value || !!search.value.trim());
function addItem(r) {
	lines.value.push({
		item_code: r.item_code,
		item_name: label(r),
		uom: r.uom,
		whole_number: !!r.whole_number,
		available: Number(r.available) || 0,
		qty: 0,
	});
	search.value = "";
}
function removeLine(l) {
	lines.value = lines.value.filter((x) => x !== l);
}
function setQty(l, v) {
	l.qty = roundQty(v, l.whole_number);
}
const issueQty = (l) => Math.min(Number(l.qty) || 0, l.available);
const leftAfter = (l) => roundQty(Math.max(0, l.available - issueQty(l)), l.whole_number);

const chosen = computed(() =>
	lines.value
		.filter((l) => issueQty(l) > 0)
		.map((l) => ({ item_code: l.item_code, qty: issueQty(l) }))
);
const error = ref("");
const busy = ref(false);

// ---- one entry (view and edit) ------------------------------------------------------
const entry = ref(null);
const entryError = ref("");
async function loadEntry() {
	const id = props.recordId;
	entryError.value = "";
	try {
		const d = await getMaterialConsumption(id);
		if (props.recordId === id) entry.value = d;
	} catch (err) {
		if (props.recordId === id) entryError.value = err.message;
	}
}
watch(
	() => props.recordId,
	(id) => {
		entry.value = null;
		if (id) loadEntry();
	},
	{ immediate: true }
);
function startEdit() {
	router.push({ path: recordPath(props.recordId), query: { edit: "1" } });
}
function onDeleted() {
	router.replace(listPath.value);
}

// ---- the form: new, or a draft pre-filled -------------------------------------------
let filled = "";
function resetForm() {
	costCode.value = null;
	postingDate.value = today.value;
	lines.value = [];
	search.value = "";
	error.value = "";
}
function fillFrom(d) {
	resetForm();
	postingDate.value = d.posting_date || today.value;
	costCode.value = d.cost_code_type
		? {
				type: d.cost_code_type.toLowerCase(),
				group_code: d.cost_code_group || "",
				item_code: d.cost_code_item || "",
				label: d.cost_code_label || "",
		  }
		: null;
	const onHand = Object.fromEntries(stock.value.map((r) => [r.item_code, r]));
	lines.value = (d.items || []).map((it) => ({
		item_code: it.item_code,
		item_name: it.item_name || it.item_code,
		uom: it.uom,
		whole_number: !!it.whole_number,
		available: Number(onHand[it.item_code]?.available) || 0,
		qty: Number(it.qty) || 0,
	}));
}
watch(
	() => [mode.value, stockLoaded.value, entry.value],
	([m, ready, d]) => {
		if (!formOpen.value || !ready) return;
		if (m === "new" && filled !== "new") {
			filled = "new";
			resetForm();
		} else if (m === "edit" && d && d.name === props.recordId && filled !== d.name) {
			// Only a draft is edited; anything else opens in view.
			if (d.docstatus !== 0) {
				router.replace(recordPath(d.name));
				return;
			}
			filled = d.name;
			fillFrom(d);
		}
	}
);

async function save() {
	if (!chosen.value.length || busy.value) return;
	error.value = "";
	busy.value = true;
	try {
		const res = await saveMaterialConsumption({
			...(mode.value === "edit" ? { name: props.recordId } : {}),
			project: props.projectId,
			posting_date: postingDate.value || undefined,
			cost_code: costCode.value,
			items: chosen.value,
		});
		showToast(__("Material consumption {0} saved as a draft", [res.name]));
		entry.value = res;
		await router.replace(recordPath(res.name));
	} catch (err) {
		error.value = err.message;
		window.scrollTo({ top: 0, behavior: "smooth" });
	} finally {
		busy.value = false;
	}
}

// ---- the entries on this project: a page at a time, state and search on the server ----------
const STATUS_FILTERS = [
	{ value: "", label: __("All") },
	{ value: "Draft", label: __("Draft") },
	{ value: "Submitted", label: __("Submitted") },
	{ value: "Cancelled", label: __("Cancelled") },
];
const statusFilter = ref(
	STATUS_FILTERS.some((f) => f.value === route.query.status) ? route.query.status : ""
);
const mineOnly = ref(false);
const list = usePagedList(async ({ start, page_length, search: text }) => {
	const res = await listMaterialConsumption({
		project: props.projectId,
		filters: mineOnly.value ? JSON.stringify([["owner", "=", session.user]]) : undefined,
		status: statusFilter.value || undefined,
		search: text || undefined,
		start,
		page_length,
	});
	const rows = res.rows || [];
	const total = res.total_count || 0;
	return { rows, total, has_more: start + rows.length < total };
});
const { rows: past, total, hasMore, loading, loadingMore } = list;
watch(list.error, (msg) => msg && showToast(msg, "error"));
watch([statusFilter, mineOnly], () => list.load());
watch(
	() => [props.projectId, mode.value],
	([, m]) => {
		filled = "";
		if (formOpen.value) loadStock();
		else if (m === "list") list.load();
	},
	{ immediate: true }
);

const pastRows = computed(() =>
	past.value.map((c) => {
		const items = c.items || [];
		const first = items[0];
		let headline = c.name;
		if (first) {
			const one = `${first.label} · ${qtyText(first)}`;
			headline = items.length > 1 ? __("{0} and {1} more", [one, items.length - 1]) : one;
		}
		return {
			key: c.name,
			to: recordPath(c.name),
			headline,
			subs: [
				`${fmtDate(c.posting_date)} · ${c.name}`,
				c.cost_code_label ? __("Cost code {0}", [c.cost_code_label]) : "",
			],
			pill: stateOf(c),
			pillClass: STATE_PILL[c.docstatus] || "bg-ink-100 text-ink-700",
		};
	})
);

const viewFacts = computed(() => {
	const d = entry.value;
	if (!d) return [];
	return [
		{ label: __("Date"), value: fmtDate(d.posting_date) },
		{ label: __("Project"), value: d.project_name || projectLabel.value },
		{ label: __("From"), value: d.from_warehouse || "—" },
		{ label: __("Cost code"), value: d.cost_code_label || __("None") },
		...(d.stock_entry_type && d.stock_entry_type !== "Material Issue"
			? [{ label: __("Type"), value: d.stock_entry_type }]
			: []),
		{ label: __("Recorded by"), value: d.owner_name || d.owner },
	];
});

const formContext = computed(() => [
	{ label: __("Project"), value: projectLabel.value },
	...(storeName.value ? [{ label: __("From"), value: storeName.value }] : []),
	...(mode.value === "edit" ? [{ label: __("Entry"), value: props.recordId }] : []),
]);
const primaryLabel = computed(() => {
	const n = chosen.value.length;
	if (!n) return __("Add an item used");
	return n === 1 ? __("Save 1 item as a draft") : __("Save {0} items as a draft", [n]);
});
const searchPlaceholder = computed(() => {
	const n = inStock.value.length;
	if (!n) return __("Nothing in stock in this site store");
	return n === 1
		? __("Tap to see 1 item in stock, or type")
		: __("Tap to see {0} items in stock, or type", [n]);
});
</script>

<template>
	<!-- the list -->
	<FieldRecordList
		v-if="mode === 'list'"
		:title="mineOnly ? __('My material consumption') : __('Material consumption')"
		:rows="pastRows"
		:loading="loading"
		:total="total"
		:has-more="hasMore"
		:loading-more="loadingMore"
		searchable
		:search="list.search.value"
		:search-placeholder="__('Entry id or item')"
		:filters="STATUS_FILTERS"
		:filter="statusFilter"
		:new-label="__('+ New material consumption')"
		:can-create="canRecord"
		:empty-title="__('No consumption on this project')"
		:empty-text="__('Material taken from the site store and used is listed here.')"
		:mine="mineOnly"
		@update:search="(v) => (list.search.value = v)"
		@update:filter="(v) => (statusFilter = v)"
		@update:mine="(v) => (mineOnly = v)"
		@more="list.loadMore"
	/>

	<!-- one entry, read-only, with its action bar -->
	<div v-else-if="mode === 'view'" class="px-4 pt-4 field-page-pad" data-mi-view>
		<p v-if="entryError" class="py-5 text-sm text-danger-700">{{ entryError }}</p>
		<p v-else-if="!entry" class="py-5 text-sm text-ink-500">{{ __("Loading…") }}</p>
		<template v-else>
			<div class="bg-ink-50 rounded-2xl px-4 py-3 mb-4 space-y-1">
				<div class="flex items-center gap-2">
					<p class="flex-1 text-base font-semibold text-ink-900">{{ entry.name }}</p>
					<span
						class="text-xs px-2.5 py-1 rounded-full"
						:class="STATE_PILL[entry.docstatus] || 'bg-ink-100 text-ink-700'"
						data-mi-state
						>{{ stateOf(entry) }}</span
					>
				</div>
				<div
					v-for="c in viewFacts"
					:key="c.label"
					class="flex items-baseline gap-2 text-sm"
				>
					<span class="text-ink-500 flex-shrink-0">{{ c.label }}</span>
					<span class="text-ink-900 font-medium min-w-0 break-words">{{ c.value }}</span>
				</div>
			</div>

			<p class="text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-2 px-1">
				{{ __("Items ({0})", [(entry.items || []).length]) }}
			</p>
			<div class="grid gap-2 md:grid-cols-2">
				<div
					v-for="(it, i) in entry.items"
					:key="`${it.item_code}-${i}`"
					class="border border-ink-200 rounded-2xl px-4 py-3 bg-white flex items-start gap-3"
					data-mi-view-item
				>
					<div class="flex-1 min-w-0">
						<p class="text-base font-medium text-ink-900 break-words">
							{{ it.item_name || it.item_code }}
						</p>
						<p class="text-xs text-ink-500 truncate">{{ it.item_code }}</p>
					</div>
					<p class="text-base font-semibold text-ink-900 tabular-nums whitespace-nowrap">
						{{ qtyText(it) }}
					</p>
				</div>
			</div>
		</template>
		<FieldRecordActions
			v-if="entry"
			doctype="Stock Entry"
			:name="recordId"
			:noun="__('material consumption')"
			@edit="startEdit"
			@changed="loadEntry"
			@deleted="onDeleted"
		/>
	</div>

	<!-- the form: new, or editing a draft -->
	<FieldForm
		v-else
		:context="formContext"
		:primary-label="primaryLabel"
		:disabled="!chosen.length"
		:busy="busy"
		@submit="save"
	>
		<p v-if="error" class="bg-danger-50 rounded-2xl px-4 py-3 text-sm text-danger-700">
			{{ error }}
		</p>

		<p v-if="!stockLoaded" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
		<template v-else-if="stock.length || lines.length">
			<div>
				<p class="text-sm font-medium text-ink-700 mb-2">
					{{ __("Cost code") }}
					<span class="text-ink-400 font-normal">{{ __("(optional)") }}</span>
				</p>
				<FieldCostCodePicker v-model="costCode" :project-id="projectId" />
				<p class="text-xs text-ink-500 mt-1.5 px-1">
					{{
						__(
							"Which part of the estimate the material went into. General consumables can stay uncoded."
						)
					}}
				</p>
			</div>

			<div>
				<label class="block text-sm font-medium text-ink-700 mb-2" for="mi-date">{{
					__("Date used")
				}}</label>
				<input
					id="mi-date"
					v-model="postingDate"
					type="date"
					:max="today || undefined"
					class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
					data-mi-date
				/>
			</div>

			<div>
				<label class="block text-sm font-medium text-ink-700 mb-2" for="mi-search">{{
					__("Add an item")
				}}</label>
				<input
					id="mi-search"
					v-model="search"
					type="search"
					autocomplete="off"
					:placeholder="searchPlaceholder"
					class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
					data-mi-search
					@focus="openList"
					@click="openList"
					@blur="closeListSoon"
				/>
				<div
					v-if="showList && results.length"
					class="mt-2 border border-ink-200 rounded-2xl overflow-hidden"
					data-mi-list
				>
					<p class="px-4 py-2 bg-ink-50 text-xs text-ink-500 border-b border-ink-100">
						{{
							search.trim()
								? __("{0} of {1} match", [results.length, inStock.length])
								: __("{0} in stock", [inStock.length])
						}}
					</p>
					<div class="max-h-80 overflow-y-auto overscroll-contain">
						<button
							v-for="r in results"
							:key="r.item_code"
							type="button"
							class="w-full flex items-center gap-2 px-4 py-3 min-h-[52px] text-start bg-white border-b border-ink-100 last:border-0 active:bg-brand-50"
							@mousedown.prevent
							@click="addItem(r)"
						>
							<span class="flex-1 min-w-0">
								<span class="block text-base text-ink-900 truncate">{{
									label(r)
								}}</span>
								<span class="block text-xs text-ink-500">{{
									[__("{0} {1} available", [r.available, r.uom]), r.item_code]
										.filter(Boolean)
										.join(" · ")
								}}</span>
							</span>
							<span class="text-brand-700 text-xl">+</span>
						</button>
					</div>
				</div>
				<p v-else-if="search.trim()" class="mt-2 text-sm text-ink-500 px-1">
					{{
						__("Nothing in this site store matches. Received material shows up here.")
					}}
				</p>
			</div>

			<div v-if="lines.length" class="space-y-3">
				<p class="text-sm font-medium text-ink-700">
					{{ __("Issuing ({0})", [lines.length]) }}
				</p>
				<div
					v-for="l in lines"
					:key="l.item_code"
					class="border border-ink-200 rounded-2xl px-3 py-3"
					data-mi-line
				>
					<div class="flex items-start gap-2 mb-2">
						<p class="flex-1 min-w-0 text-base font-medium text-ink-900">
							{{ l.item_name }}
						</p>
						<button
							type="button"
							class="w-11 h-11 -me-1 -mt-1 flex items-center justify-center text-ink-400 active:text-danger-600"
							:aria-label="__('Remove {0}', [l.item_name])"
							@click="removeLine(l)"
						>
							<svg
								width="18"
								height="18"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="2"
								stroke-linecap="round"
								aria-hidden="true"
							>
								<path d="M18 6 6 18M6 6l12 12" />
							</svg>
						</button>
					</div>
					<FieldStepper
						:model-value="Number(l.qty) || 0"
						:min="0"
						:max="l.available"
						:step="l.whole_number ? 1 : 0.5"
						:whole="l.whole_number"
						:unit="l.uom ? ' ' + l.uom : ''"
						compact
						@update:model-value="(v) => setQty(l, v)"
					/>
					<p v-if="l.whole_number" class="mt-1 text-xs text-ink-500 text-center">
						{{ __("Whole numbers only ({0})", [l.uom]) }}
					</p>
					<div class="grid grid-cols-3 gap-2 mt-3 text-center">
						<div class="bg-ink-50 rounded-xl py-2">
							<p class="text-[11px] uppercase tracking-wider text-ink-500">
								{{ __("In stock") }}
							</p>
							<p class="text-sm font-semibold text-ink-900 tabular-nums">
								{{ l.available }}
							</p>
						</div>
						<div class="bg-brand-50 rounded-xl py-2">
							<p class="text-[11px] uppercase tracking-wider text-brand-700">
								{{ __("Using now") }}
							</p>
							<p class="text-sm font-semibold text-brand-700 tabular-nums">
								{{ issueQty(l) }}
							</p>
						</div>
						<div class="bg-ink-50 rounded-xl py-2">
							<p class="text-[11px] uppercase tracking-wider text-ink-500">
								{{ __("Left after") }}
							</p>
							<p
								class="text-sm font-semibold tabular-nums"
								:class="leftAfter(l) === 0 ? 'text-warning-700' : 'text-ink-900'"
							>
								{{ leftAfter(l) }}
							</p>
						</div>
					</div>
				</div>
			</div>
			<p v-else class="text-sm text-ink-500">
				{{
					__(
						"Tap the field above to see what is in stock, and type to narrow it. Only what you add is recorded."
					)
				}}
			</p>
		</template>
		<div v-else class="bg-ink-50 rounded-2xl px-4 py-10 text-center">
			<p class="text-base font-medium text-ink-900">
				{{ __("Nothing in this site store") }}
			</p>
			<p class="mt-1 text-sm text-ink-600">
				{{ __("Confirm deliveries first: received material shows up here.") }}
			</p>
		</div>
	</FieldForm>
</template>

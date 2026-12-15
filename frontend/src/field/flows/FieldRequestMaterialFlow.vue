<script setup>
// Request material (prototype SiteRequestMaterialFlow, S231/S493): the same request as the desktop
// form (NewMaterialRequestView), on a phone. Four screens on one route:
//   - the list (the requests on this project the person may read; "Mine" keeps their own),
//     searched, filtered by status and sorted on the server; a card opens the request. The
//     project home's tile opens it on "Not approved yet" (?status=open), the chip it counts;
//   - the record view (/p/:projectId/request-material/:recordId): its lines (item, qty, unit,
//     note, cost code), needed by, raised on, status, approval state and the sent-back reason,
//     and the one action bar (FieldRecordActions: Edit a draft, Submit for Approval / Approve /
//     Reject... by the person's permissions and the workflow, Delete a draft);
//   - the form, new (?new=1) or editing a draft (:recordId?edit=1).
// A line is an Item from the Item master, picked from a list (A to Z, a page at a time, searched
// on the server), with its unit from the item, a quantity, an optional note and an optional cost
// code that carries into the purchase order. Someone who may create items can add a missing one.
//
// The request is saved through the desktop's save_material_request (the same validations, company
// and store defaults) as a DRAFT only; sending it for approval is the record view's action bar.
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { watchDebounced } from "@vueuse/core";
import FieldForm from "../components/FieldForm.vue";
import FieldRecordList from "../components/FieldRecordList.vue";
import FieldRecordActions from "../components/FieldRecordActions.vue";
import FieldStepper from "../components/FieldStepper.vue";
import FieldSheet from "../components/FieldSheet.vue";
import FieldCostCodePicker from "../components/FieldCostCodePicker.vue";
import { projectName } from "../useProjectName";
import { usePagedList } from "../usePagedList";
import { saveMaterialRequest } from "@/data/procurementApi";
import {
	createItem as createItemApi,
	getMyMaterialRequest,
	listItems,
	listMyMaterialRequests,
	listUoms,
} from "@/data/fieldMaterialApi";
import { usePermissions } from "@/composables/usePermissions";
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
const { canCreate } = usePermissions();
const session = useSessionStore();

const canRequest = computed(() => canCreate("materialRequest"));
const canManageItems = computed(() => canCreate("item"));
const mode = computed(() => {
	if (props.recordId) return route.query.edit === "1" ? "edit" : "view";
	return route.query.new === "1" && canRequest.value ? "new" : "list";
});
const formOpen = computed(() => mode.value === "new" || mode.value === "edit");
const projectLabel = computed(() => projectName(props.projectId) || props.projectId);
const listPath = computed(() => `/p/${encodeURIComponent(props.projectId)}/request-material`);
const recordPath = (name) => `${listPath.value}/${encodeURIComponent(name)}`;

// ---- status: the requester's question is "approved yet?" --------------------------------
// The approval state until it is approved, then the order status the desktop list shows.
function statusOf(m) {
	const wf = m.workflow_state;
	if (wf === "Pending Approval" || wf === "Rejected") return wf;
	if (m.docstatus === 2) return "Cancelled";
	return m.status || "Draft";
}
function pillTone(st) {
	if (/Pending|Draft|Requested/.test(st)) return "bg-warning-50 text-warning-700";
	if (/Rejected|Cancelled|Stopped/.test(st)) return "bg-danger-50 text-danger-700";
	if (/Approved|Ordered|Received|Submitted|Issued|Transferred/.test(st))
		return "bg-success-50 text-success-700";
	return "bg-ink-100 text-ink-700";
}
// "Pending" is ERPNext's status for an approved request nothing has been ordered against yet.
const statusLabel = (st) => (st === "Pending" ? __("Approved") : __(st));

// ---- my past requests on this project ---------------------------------------------
const STATUS_FILTERS = [
	{ value: "", label: __("All") },
	{ value: "open", label: __("Not approved yet") },
	{ value: "draft", label: __("Draft") },
	{ value: "pending", label: __("Pending approval") },
	{ value: "approved", label: __("Approved") },
	{ value: "rejected", label: __("Rejected") },
	{ value: "ordered", label: __("Ordered/Received") },
];
const SORTS = [
	{ value: "newest", label: __("Newest first") },
	{ value: "oldest", label: __("Oldest first") },
];
const statusFilter = ref(
	STATUS_FILTERS.some((f) => f.value === route.query.status) ? route.query.status : ""
);
const sort = ref("newest");
const mineOnly = ref(false);
// A page at a time (utils/field_paging); search, filter and sort apply on the server.
const list = usePagedList((args) =>
	listMyMaterialRequests({
		project: props.projectId,
		...args,
		status_filter: statusFilter.value,
		sort: sort.value,
		mine: mineOnly.value,
	})
);
const { rows: past, total, hasMore, loading, loadingMore } = list;
watch(list.error, (msg) => msg && showToast(msg, "error"));
watch(
	() => [props.projectId, mode.value, statusFilter.value, sort.value, mineOnly.value],
	() => {
		if (mode.value === "list") list.load();
	},
	{ immediate: true }
);

const pastRows = computed(() =>
	past.value.map((m) => {
		const st = statusOf(m);
		const n = m.item_count || 0;
		return {
			key: m.name,
			to: recordPath(m.name),
			headline: m.first_item
				? n > 1
					? __("{0} and {1} more", [m.first_item, n - 1])
					: m.first_item
				: m.name,
			subs: [
				__("{0} · raised {1}", [m.name, fmtDate(m.transaction_date)]),
				m.owner && m.owner !== session.user ? __("By {0}", [m.owner_name || m.owner]) : "",
				m.schedule_date ? __("Needed by {0}", [fmtDate(m.schedule_date)]) : "",
				m.workflow_state === "Rejected" && m.rejection_reason
					? __("Rejected: {0}", [m.rejection_reason])
					: "",
			],
			pill: statusLabel(st),
			pillClass: pillTone(st),
		};
	})
);

// ---- one request (view, and the start of an edit) ---------------------------------------
const mr = ref(null);
const mrError = ref("");
async function loadRequest() {
	const id = props.recordId;
	mrError.value = "";
	try {
		const d = await getMyMaterialRequest(id);
		if (props.recordId === id) mr.value = d;
	} catch (err) {
		if (props.recordId === id) mrError.value = err.message;
	}
}
watch(
	() => props.recordId,
	(id) => {
		mr.value = null;
		if (id) loadRequest();
	},
	{ immediate: true }
);
const mrStatus = computed(() => (mr.value ? statusOf(mr.value) : ""));
function startEdit() {
	router.push({ path: recordPath(props.recordId), query: { edit: "1" } });
}
function onDeleted() {
	router.replace(listPath.value);
}

// ---- the form's lines --------------------------------------------------------------
const lines = ref([]); // { item_code, item_name, uom, whole_number, qty, description, cost_code, rate, noteOpen }
const chosen = computed(() => new Set(lines.value.map((l) => l.item_code)));
function inDays(n) {
	return new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);
}
const neededBy = ref(inDays(7));

function resetForm() {
	lines.value = [];
	neededBy.value = inDays(7);
}
// Editing starts from the request as saved; a request that is no longer a draft is only viewed.
let filledFor = "";
watch(
	() => [mode.value, mr.value],
	([m, d]) => {
		if (m === "new" && filledFor !== "new") {
			filledFor = "new";
			resetForm();
		} else if (m === "edit" && d && d.name === props.recordId && filledFor !== d.name) {
			if (d.docstatus !== 0) {
				router.replace(recordPath(d.name));
				return;
			}
			filledFor = d.name;
			neededBy.value = d.schedule_date || inDays(7);
			lines.value = (d.items || []).map((it) => ({
				item_code: it.item_code,
				item_name: it.item_name || it.item_code,
				uom: it.uom || "",
				whole_number: !!it.whole_number,
				qty: Number(it.qty) || 0,
				description:
					it.description && it.description !== it.item_name ? it.description : "",
				cost_code: it.cost_code || null,
				rate: Number(it.rate) || 0,
				noteOpen: false,
			}));
		} else if (m !== "new" && m !== "edit") {
			filledFor = "";
		}
	},
	{ immediate: true }
);

function addItem(i) {
	if (chosen.value.has(i.name)) return;
	lines.value.push({
		item_code: i.name,
		item_name: i.item_name || i.name,
		uom: i.stock_uom || "",
		whole_number: !!i.whole_number,
		qty: 1,
		description: "",
		cost_code: null,
		rate: Number(i.standard_rate) || 0,
		noteOpen: false,
	});
}
function removeLine(l) {
	lines.value = lines.value.filter((x) => x !== l);
}

// ---- the item picker: a list, A to Z, a page at a time, searched on the server ------------
const PICK_PAGE = 20;
const pickerOpen = ref(false);
const pickSearch = ref("");
const pickRows = ref([]);
const pickMore = ref(false);
const pickLoading = ref(false);
let pickSeq = 0;
async function loadPick(append = false) {
	const my = ++pickSeq;
	pickLoading.value = true;
	try {
		const page = await listItems({
			search: pickSearch.value,
			start: append ? pickRows.value.length : 0,
			page_length: PICK_PAGE,
		});
		if (my !== pickSeq) return;
		pickRows.value = append ? [...pickRows.value, ...page.rows] : page.rows;
		pickMore.value = page.has_more;
	} catch (err) {
		if (my === pickSeq) showToast(err.message, "error");
	} finally {
		if (my === pickSeq) pickLoading.value = false;
	}
}
function openPicker() {
	pickerOpen.value = true;
	pickSearch.value = "";
	pickRows.value = [];
	loadPick();
}
watchDebounced(
	pickSearch,
	() => {
		if (pickerOpen.value) loadPick();
	},
	{ debounce: 300 }
);

// ---- a missing item ------------------------------------------------------------
const ITEM_GROUP = "Materials"; // the standard group the stock masters keep (api.stock_masters)
const createOpen = ref(false);
const draft = ref({ name: "", code: "", uom: "" });
const createError = ref("");
const creatingItem = ref(false);
const uoms = ref([]);
async function openCreate() {
	draft.value = { name: pickSearch.value.trim(), code: "", uom: "" };
	createError.value = "";
	pickerOpen.value = false;
	createOpen.value = true;
	if (!uoms.value.length) {
		try {
			uoms.value = (await listUoms()).map((u) => u.name);
		} catch {
			uoms.value = [];
		}
	}
}
async function createItem() {
	createError.value = "";
	const name = draft.value.name.trim();
	const code = draft.value.code.trim();
	if (!name || !code) {
		createError.value = __("An item needs a name and a code.");
		return;
	}
	creatingItem.value = true;
	try {
		const doc = await createItemApi({
			item_code: code,
			item_name: name,
			stock_uom: draft.value.uom || undefined,
			item_group: ITEM_GROUP,
		});
		addItem(doc);
		createOpen.value = false;
	} catch (err) {
		createError.value = err.message;
	} finally {
		creatingItem.value = false;
	}
}

// ---- save as a draft ----------------------------------------------------------------
const valid = computed(() => lines.value.filter((l) => Number(l.qty) > 0));
const busy = ref(false);

async function save() {
	if (!valid.value.length || busy.value) return;
	busy.value = true;
	try {
		const saved = await saveMaterialRequest({
			...(mode.value === "edit" ? { name: props.recordId } : {}),
			project: props.projectId,
			schedule_date: neededBy.value,
			items: valid.value.map((l) => ({
				item_code: l.item_code,
				description: l.description.trim(),
				qty: Number(l.qty),
				uom: l.uom || null,
				rate: Number(l.rate) || 0,
				cost_code: l.cost_code || null,
			})),
		});
		showToast(
			mode.value === "edit"
				? __("{0} saved", [saved.name])
				: __("{0} saved as a draft", [saved.name])
		);
		filledFor = "";
		if (mode.value === "edit") {
			mr.value = null;
			await router.replace(recordPath(saved.name));
			loadRequest();
		} else {
			router.replace(recordPath(saved.name));
		}
	} catch (err) {
		showToast(err.message, "error");
	} finally {
		busy.value = false;
	}
}

const primaryLabel = computed(() => {
	const n = valid.value.length;
	if (!n) return __("Add an item to save");
	return n === 1 ? __("Save draft · 1 item") : __("Save draft · {0} items", [n]);
});
</script>

<template>
	<FieldRecordList
		v-if="mode === 'list'"
		:title="mineOnly ? __('My material requests') : __('Material requests')"
		:rows="pastRows"
		:loading="loading"
		:total="total"
		:has-more="hasMore"
		:loading-more="loadingMore"
		:new-label="__('+ New material request')"
		:can-create="canRequest"
		:empty-title="__('No material requests on this project')"
		:empty-text="__('Requests raised here are listed with their status.')"
		searchable
		:search="list.search.value"
		:search-placeholder="__('Request id or item')"
		:filters="STATUS_FILTERS"
		:filter="statusFilter"
		:sorts="SORTS"
		:sort="sort"
		@update:search="(v) => (list.search.value = v)"
		@update:filter="(v) => (statusFilter = v)"
		@update:sort="(v) => (sort = v)"
		:mine="mineOnly"
		@update:mine="(v) => (mineOnly = v)"
		@more="list.loadMore"
	/>

	<!-- one request, read-only, with its action bar -->
	<div v-else-if="mode === 'view'" class="px-4 pt-4 field-page-pad" data-mr-view>
		<p v-if="mrError" class="py-5 text-sm text-danger-700">{{ mrError }}</p>
		<p v-else-if="!mr" class="py-5 text-sm text-ink-500">{{ __("Loading…") }}</p>
		<template v-else>
			<div class="bg-ink-50 rounded-2xl px-4 py-3 mb-4 space-y-1">
				<div class="flex items-center gap-2">
					<p class="flex-1 text-base font-semibold text-ink-900">{{ mr.name }}</p>
					<span
						class="text-xs px-2.5 py-1 rounded-full"
						:class="pillTone(mrStatus)"
						data-mr-status
						>{{ statusLabel(mrStatus) }}</span
					>
				</div>
				<div
					v-for="c in [
						{
							label: __('Project'),
							value: mr.project_name || projectLabel,
						},
						{ label: __('Raised on'), value: fmtDate(mr.transaction_date) },
						{
							label: __('Needed by'),
							value: mr.schedule_date ? fmtDate(mr.schedule_date) : '—',
						},
						{ label: __('Status'), value: statusLabel(mr.status || 'Draft') },
						...(mr.workflow_state
							? [{ label: __('Approval'), value: __(mr.workflow_state) }]
							: []),
					]"
					:key="c.label"
					class="flex items-baseline gap-2 text-sm"
				>
					<span class="text-ink-500 flex-shrink-0">{{ c.label }}</span>
					<span class="text-ink-900 font-medium min-w-0 break-words">{{ c.value }}</span>
				</div>
			</div>

			<div
				v-if="mr.workflow_state === 'Rejected' && mr.rejection_reason"
				class="rounded-2xl border border-danger-200 bg-danger-50 px-4 py-3 mb-4 text-sm text-danger-700"
				data-mr-sent-back
			>
				<p class="font-medium">{{ __("Sent back") }}</p>
				<p class="mt-0.5 break-words">{{ mr.rejection_reason }}</p>
			</div>

			<p class="text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-2 px-1">
				{{ __("Items ({0})", [(mr.items || []).length]) }}
			</p>
			<div class="grid gap-2 md:grid-cols-2">
				<div
					v-for="it in mr.items"
					:key="it.name"
					class="border border-ink-200 rounded-2xl px-4 py-3 bg-white"
					data-mr-view-line
				>
					<div class="flex items-start gap-2">
						<div class="flex-1 min-w-0">
							<p class="text-base font-medium text-ink-900 break-words">
								{{ it.item_name || it.item_code }}
							</p>
							<p
								v-if="it.item_code !== it.item_name"
								class="text-xs text-ink-500 truncate"
							>
								{{ it.item_code }}
							</p>
						</div>
						<span class="text-base font-semibold text-ink-900 tabular-nums">
							{{ [it.qty, it.uom].filter((x) => x !== null && x !== "").join(" ") }}
						</span>
					</div>
					<p
						v-if="
							(it.description && it.description !== it.item_name) ||
							it.cost_code?.label
						"
						class="mt-1 text-sm text-ink-600 break-words"
					>
						{{
							[
								it.description && it.description !== it.item_name
									? it.description
									: "",
								it.cost_code?.label || "",
							]
								.filter(Boolean)
								.join(" · ")
						}}
					</p>
				</div>
			</div>
		</template>
		<FieldRecordActions
			v-if="mr"
			doctype="Material Request"
			:name="recordId"
			:noun="__('request')"
			@edit="startEdit"
			@changed="loadRequest"
			@deleted="onDeleted"
		/>
	</div>

	<!-- the form: new, or editing a draft -->
	<template v-else>
		<p v-if="mode === 'edit' && mrError" class="px-4 py-5 text-sm text-danger-700">
			{{ mrError }}
		</p>
		<p v-else-if="mode === 'edit' && !mr" class="px-4 py-5 text-sm text-ink-500">
			{{ __("Loading…") }}
		</p>
		<FieldForm
			v-else
			:context="[
				{ label: __('Project'), value: projectLabel },
				...(mode === 'edit' ? [{ label: __('Request'), value: recordId }] : []),
			]"
			:primary-label="primaryLabel"
			:disabled="!valid.length"
			:busy="busy"
			@submit="save"
		>
			<!-- the lines -->
			<div v-if="lines.length" class="space-y-3">
				<p class="text-sm font-medium text-ink-700">
					{{ __("Items ({0})", [lines.length]) }}
				</p>
				<div
					v-for="l in lines"
					:key="l.item_code"
					class="border border-ink-200 rounded-2xl px-3 py-3 space-y-3"
					data-mr-line
				>
					<div class="flex items-start gap-2">
						<div class="flex-1 min-w-0">
							<p class="text-base font-medium text-ink-900">{{ l.item_name }}</p>
							<p v-if="l.item_code !== l.item_name" class="text-xs text-ink-500">
								{{ l.item_code }}
							</p>
						</div>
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
						v-model="l.qty"
						:min="0"
						:step="1"
						:whole="l.whole_number"
						:unit="l.uom ? ' ' + l.uom : ''"
						compact
					/>
					<FieldCostCodePicker
						v-model="l.cost_code"
						:project-id="projectId"
						:placeholder="__('Cost code (optional)')"
						compact
					/>
					<div>
						<input
							v-if="l.noteOpen || l.description"
							v-model="l.description"
							type="text"
							:placeholder="__('Brand, spec, where it is needed')"
							class="w-full h-11 px-3 text-sm border border-ink-200 rounded-xl bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
						/>
						<button
							v-else
							type="button"
							class="min-h-[44px] text-sm text-brand-700"
							@click="l.noteOpen = true"
						>
							{{ __("+ Add a note") }}
						</button>
					</div>
				</div>
			</div>

			<button
				type="button"
				class="w-full min-h-[52px] px-4 rounded-2xl border-2 border-dashed border-brand-200 text-base font-medium text-brand-700 active:bg-brand-50"
				data-mr-add-item
				@click="openPicker"
			>
				{{ __("+ Add an item") }}
			</button>

			<div>
				<label class="block text-sm font-medium text-ink-700 mb-2" for="mr-needed">{{
					__("Needed by")
				}}</label>
				<input
					id="mr-needed"
					v-model="neededBy"
					type="date"
					class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
				/>
			</div>
		</FieldForm>

		<!-- the item picker: the list shows at once; the keyboard opens only on tapping the search -->
		<FieldSheet
			v-if="pickerOpen"
			tall
			:title="__('Add an item')"
			:sub="__('Tap an item to add it. Add as many as you need.')"
			@close="pickerOpen = false"
		>
			<div class="sticky top-0 z-10 bg-white px-4 pt-3 pb-2 border-b border-ink-100">
				<input
					v-model="pickSearch"
					type="search"
					autocomplete="off"
					:placeholder="__('Search an item name or code')"
					class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
					data-mr-search
				/>
			</div>
			<div data-mr-results>
				<button
					v-for="i in pickRows"
					:key="i.name"
					type="button"
					class="w-full flex items-center gap-2 px-4 py-3 min-h-[52px] text-start bg-white border-b border-ink-100 active:bg-brand-50"
					:aria-pressed="chosen.has(i.name)"
					@click="addItem(i)"
				>
					<span class="flex-1 min-w-0">
						<span class="block text-base text-ink-900 truncate">{{
							i.item_name || i.name
						}}</span>
						<span class="block text-xs text-ink-500">{{
							[i.item_code, i.stock_uom].filter(Boolean).join(" · ")
						}}</span>
					</span>
					<span
						v-if="chosen.has(i.name)"
						class="text-xs px-2.5 py-1 rounded-full bg-success-50 text-success-700 whitespace-nowrap"
						data-mr-added
						>{{ __("Added") }}</span
					>
					<span v-else class="text-brand-700 text-xl" aria-hidden="true">+</span>
				</button>
			</div>
			<div class="px-4 py-3 space-y-2">
				<p v-if="pickLoading && !pickRows.length" class="text-sm text-ink-500">
					{{ __("Loading…") }}
				</p>
				<template v-else-if="!pickRows.length">
					<p class="text-sm text-ink-500">
						{{
							pickSearch.trim()
								? __("No item matches “{0}”.", [pickSearch.trim()])
								: __("No items yet.")
						}}
					</p>
				</template>
				<button
					v-if="pickMore"
					type="button"
					class="w-full h-12 rounded-xl border border-ink-200 bg-white text-base font-medium text-ink-700 active:bg-ink-50 disabled:opacity-50"
					:disabled="pickLoading"
					@click="loadPick(true)"
				>
					{{ pickLoading ? __("Loading…") : __("Load more") }}
				</button>
				<button
					v-if="canManageItems"
					type="button"
					class="w-full min-h-[44px] px-4 rounded-xl border border-brand-200 bg-brand-50 text-brand-700 font-medium"
					data-mr-create-item
					@click="openCreate"
				>
					{{ __("+ Create a new item") }}
				</button>
				<p v-else class="text-sm text-ink-500">
					{{ __("Missing an item? Ask the store or procurement to add it.") }}
				</p>
			</div>
			<template #footer>
				<button
					type="button"
					class="w-full h-12 rounded-xl bg-brand-600 text-white text-base font-semibold"
					@click="pickerOpen = false"
				>
					{{ lines.length ? __("Done · {0} added", [lines.length]) : __("Done") }}
				</button>
			</template>
		</FieldSheet>

		<FieldSheet
			v-if="createOpen"
			:title="__('New item')"
			:sub="__('Added to the item list for everyone. Group: Materials.')"
			@close="createOpen = false"
		>
			<div class="px-4 py-4 space-y-4">
				<div>
					<label class="block text-sm text-ink-700 mb-1.5" for="mr-new-name">{{
						__("Item name")
					}}</label>
					<input
						id="mr-new-name"
						v-model="draft.name"
						type="text"
						class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl bg-white"
					/>
				</div>
				<div>
					<label class="block text-sm text-ink-700 mb-1.5" for="mr-new-code">{{
						__("Item code")
					}}</label>
					<input
						id="mr-new-code"
						v-model="draft.code"
						type="text"
						autocapitalize="characters"
						class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl bg-white"
					/>
				</div>
				<div>
					<label class="block text-sm text-ink-700 mb-1.5" for="mr-new-uom">{{
						__("Unit")
					}}</label>
					<select
						id="mr-new-uom"
						v-model="draft.uom"
						class="w-full h-12 px-3 text-base border border-ink-200 rounded-xl bg-white"
					>
						<option value="">{{ __("Choose a unit") }}</option>
						<option v-for="u in uoms" :key="u" :value="u">{{ u }}</option>
					</select>
				</div>
				<p v-if="createError" class="text-sm text-danger-700">{{ createError }}</p>
			</div>
			<template #footer>
				<button
					type="button"
					class="w-full h-12 rounded-xl bg-brand-600 text-white text-base font-semibold disabled:opacity-40"
					:disabled="creatingItem"
					@click="createItem"
				>
					{{ creatingItem ? __("Saving…") : __("Create and add") }}
				</button>
			</template>
		</FieldSheet>
	</template>
</template>

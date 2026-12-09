<script setup>
// Request material (prototype SiteRequestMaterialFlow, S231/S493): the same request as the desktop
// form (NewMaterialRequestView), on a phone. It opens on my requests on this project; ?new=1 is the
// form. A line is an Item from the Item master, found by typing (nothing is listed until you type),
// with its unit from the item, a quantity, an optional note and an optional cost code that carries
// into the purchase order. Someone who may create items can add a missing one; everyone else is
// told to ask for it.
//
// The request is saved through the desktop's save_material_request, so the same validations,
// company and store defaults apply, and then sent on with the workflow's "Submit for Approval"
// when that step is open to this person. When it is not (a site engineer raises, the PM sends it
// on), it stays a draft, as on the desktop.
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { watchDebounced } from "@vueuse/core";
import FieldForm from "../components/FieldForm.vue";
import FieldRecordList from "../components/FieldRecordList.vue";
import FieldStepper from "../components/FieldStepper.vue";
import FieldSheet from "../components/FieldSheet.vue";
import FieldCostCodePicker from "../components/FieldCostCodePicker.vue";
import { projectName } from "../useProjectName";
import { usePagedList } from "../usePagedList";
import { saveMaterialRequest } from "@/data/procurementApi";
import { applyWorkflowAction, getWorkflowInfo } from "@/data/workflowApi";
import {
	createItem as createItemApi,
	listMyMaterialRequests,
	listUoms,
	searchItems,
} from "@/data/fieldMaterialApi";
import { usePermissions } from "@/composables/usePermissions";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({ projectId: { type: String, required: true } });
const router = useRouter();
const route = useRoute();
const { canCreate } = usePermissions();

const canRequest = computed(() => canCreate("materialRequest"));
const canManageItems = computed(() => canCreate("item"));
// The screen opens on my past entries; ?new=1 is the form (only for someone who may raise one).
const creating = computed(() => route.query.new === "1" && canRequest.value);
const projectLabel = computed(() => projectName(props.projectId) || props.projectId);

// ---- find an item by typing ------------------------------------------------
const search = ref("");
const found = ref([]);
const searching = ref(false);
const lines = ref([]); // { item_code, item_name, uom, qty, description, cost_code, rate, noteOpen }
const chosen = computed(() => new Set(lines.value.map((l) => l.item_code)));
// The typeahead shows at most ITEM_CAP matches; one more is asked for so the screen knows the
// list was cut and can say to keep typing.
const ITEM_CAP = 8;
const matches = computed(() => found.value.filter((i) => !chosen.value.has(i.name)));
const results = computed(() => matches.value.slice(0, ITEM_CAP));
const moreMatches = computed(() => matches.value.length > ITEM_CAP);

let searchReq = 0;
watchDebounced(
	search,
	async (text) => {
		const t = (text || "").trim();
		const my = ++searchReq;
		if (!t) {
			found.value = [];
			searching.value = false;
			return;
		}
		searching.value = true;
		try {
			const rows = await searchItems(t, ITEM_CAP + 1 + chosen.value.size);
			if (my === searchReq) found.value = rows || [];
		} catch (err) {
			if (my === searchReq) found.value = [];
			showToast(err.message, "error");
		} finally {
			if (my === searchReq) searching.value = false;
		}
	},
	{ debounce: 250 }
);

function addItem(i) {
	lines.value.push({
		item_code: i.name,
		item_name: i.item_name || i.name,
		uom: i.stock_uom || "",
		qty: 1,
		description: "",
		cost_code: null,
		rate: Number(i.standard_rate) || 0,
		noteOpen: false,
	});
	search.value = "";
	found.value = [];
}
function removeLine(l) {
	lines.value = lines.value.filter((x) => x !== l);
}

// ---- a missing item ------------------------------------------------------------
const ITEM_GROUP = "Materials"; // the standard group the stock masters keep (api.stock_masters)
const createOpen = ref(false);
const draft = ref({ name: "", code: "", uom: "" });
const createError = ref("");
const creatingItem = ref(false);
const uoms = ref([]);
async function openCreate() {
	draft.value = { name: search.value.trim(), code: "", uom: "" };
	createError.value = "";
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

// ---- needed by and submit ---------------------------------------------------------
function inDays(n) {
	return new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);
}
const neededBy = ref(inDays(7));
const valid = computed(() => lines.value.filter((l) => Number(l.qty) > 0));
const busy = ref(false);

// The shipped approval flow's first step. A site may rename it; its target state is the fallback.
function submitStep(transitions) {
	return (
		transitions.find((t) => t.action === "Submit for Approval") ||
		transitions.find((t) => t.next_state === "Pending Approval") ||
		null
	);
}

async function submit() {
	if (!valid.value.length || busy.value) return;
	busy.value = true;
	let mr = null;
	try {
		mr = await saveMaterialRequest({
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
	} catch (err) {
		showToast(err.message, "error");
		busy.value = false;
		return;
	}
	try {
		const info = await getWorkflowInfo("Material Request", mr.name);
		const step = info.active ? submitStep(info.transitions || []) : null;
		if (step) {
			await applyWorkflowAction("Material Request", mr.name, step.action);
			showToast(__("Request {0} sent for approval", [mr.name]));
		} else {
			showToast(__("Request {0} saved as a draft", [mr.name]));
		}
	} catch (err) {
		showToast(
			__("Request {0} saved as a draft, but it could not be sent for approval: {1}", [
				mr.name,
				err.message,
			]),
			"error"
		);
	} finally {
		busy.value = false;
	}
	lines.value = [];
	search.value = "";
	neededBy.value = inDays(7);
	router.replace({ path: route.path }); // back to my requests, the new one on top
}

// ---- my past requests on this project ----------------------------------------
// A page at a time (utils/field_paging); reloaded on return from the form so the new one shows.
const list = usePagedList((args) => listMyMaterialRequests({ project: props.projectId, ...args }));
const { rows: past, total, hasMore, loading, loadingMore } = list;
watch(list.error, (msg) => msg && showToast(msg, "error"));
watch(
	() => [props.projectId, creating.value],
	([, isNew]) => {
		if (!isNew) list.load();
	},
	{ immediate: true }
);

function pillTone(st) {
	if (/Pending|Draft|Requested/.test(st)) return "bg-warning-50 text-warning-700";
	if (/Rejected|Cancelled|Stopped/.test(st)) return "bg-danger-50 text-danger-700";
	if (/Approved|Ordered|Received|Submitted|Issued|Transferred/.test(st))
		return "bg-success-50 text-success-700";
	return "bg-ink-100 text-ink-700";
}
const pastRows = computed(() =>
	past.value.map((m) => {
		// The requester's question is "approved yet?": the approval state until it is, then the
		// order status the desktop list shows.
		const wf = m.workflow_state;
		const st = wf === "Pending Approval" || wf === "Rejected" ? wf : m.status || "Draft";
		const n = m.item_count || 0;
		return {
			key: m.name,
			headline: m.first_item
				? n > 1
					? __("{0} and {1} more", [m.first_item, n - 1])
					: m.first_item
				: m.name,
			subs: [
				__("{0} · raised {1}", [m.name, fmtDate(m.transaction_date)]),
				m.schedule_date ? __("Needed by {0}", [fmtDate(m.schedule_date)]) : "",
				wf === "Rejected" && m.rejection_reason
					? __("Rejected: {0}", [m.rejection_reason])
					: "",
			],
			pill: __(st),
			pillClass: pillTone(st),
		};
	})
);

const primaryLabel = computed(() => {
	const n = valid.value.length;
	if (!n) return __("Add an item to submit");
	return n === 1 ? __("Submit request · 1 item") : __("Submit request · {0} items", [n]);
});
</script>

<template>
	<FieldRecordList
		v-if="!creating"
		:title="__('My material requests')"
		:rows="pastRows"
		:loading="loading"
		:total="total"
		:has-more="hasMore"
		:loading-more="loadingMore"
		@more="list.loadMore"
		:new-label="__('+ New material request')"
		:can-create="canRequest"
		:empty-title="__('No requests from you on this project')"
		:empty-text="__('Requests you raise here are listed with their status.')"
	/>
	<template v-else>
		<FieldForm
			:context="[{ label: __('Project'), value: projectLabel }]"
			:primary-label="primaryLabel"
			:disabled="!valid.length"
			:busy="busy"
			@submit="submit"
		>
			<!-- find an item -->
			<div>
				<label class="block text-sm font-medium text-ink-700 mb-2" for="mr-search">{{
					__("Add an item")
				}}</label>
				<input
					id="mr-search"
					v-model="search"
					type="search"
					autocomplete="off"
					:placeholder="__('Type an item name or code')"
					class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
					data-mr-search
				/>
				<div
					v-if="results.length"
					class="mt-2 border border-ink-200 rounded-2xl overflow-hidden"
					data-mr-results
				>
					<button
						v-for="i in results"
						:key="i.name"
						type="button"
						class="w-full flex items-center gap-2 px-4 py-3 min-h-[52px] text-left bg-white border-b border-ink-100 last:border-0 active:bg-brand-50"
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
						<span class="text-brand-700 text-xl">+</span>
					</button>
					<p
						v-if="moreMatches"
						class="px-4 py-2 bg-ink-50 text-xs text-ink-500"
						data-mr-narrow
					>
						{{ __("Keep typing to narrow") }}
					</p>
				</div>
				<p v-else-if="search.trim() && searching" class="mt-2 text-sm text-ink-500 px-1">
					{{ __("Searching…") }}
				</p>
				<div v-else-if="search.trim()" class="mt-2 text-sm text-ink-500 px-1">
					<p>{{ __("No item matches “{0}”.", [search.trim()]) }}</p>
					<button
						v-if="canManageItems"
						type="button"
						class="mt-2 min-h-[44px] px-4 rounded-xl border border-brand-200 bg-brand-50 text-brand-700 font-medium"
						@click="openCreate"
					>
						{{ __("+ Create it as a new item") }}
					</button>
					<p v-else class="mt-1">
						{{ __("Ask the store or procurement to add it to the item list.") }}
					</p>
				</div>
			</div>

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
							class="w-11 h-11 -mr-1 -mt-1 flex items-center justify-center text-ink-400 active:text-danger-600"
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
			<p v-else class="text-sm text-ink-500">
				{{ __("Type to find an item. Only what you add is listed here.") }}
			</p>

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

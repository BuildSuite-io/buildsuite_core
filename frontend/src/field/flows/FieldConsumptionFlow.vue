<script setup>
// Material consumption (prototype SiteConsumptionFlow, S231/S493/S498/S499): the phone's name for
// the desktop's Material Issue (NewConsumptionView), the same record through the same endpoints
// (api.material_consumption). It opens on my entries on this project; ?new=1 is the form: an
// optional cost code, then items from the project's site store only, each line showing In stock,
// Using now and Left after.
//
// Only someone who may create a Material Issue (the Stock Entry purpose gate) gets "+ New". The
// entry is saved as a draft, then posted when this person may submit and no workflow governs Stock
// Entry; ERPNext refuses a post larger than the store holds, and the screen says so.
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import FieldForm from "../components/FieldForm.vue";
import FieldRecordList from "../components/FieldRecordList.vue";
import FieldStepper from "../components/FieldStepper.vue";
import FieldCostCodePicker from "../components/FieldCostCodePicker.vue";
import { projectName } from "../useProjectName";
import { usePagedList } from "../usePagedList";
import {
	getSiteStock,
	listMaterialConsumption,
	saveMaterialConsumption,
	submitMaterialConsumption,
} from "@/data/materialConsumptionApi";
import { getWorkflowInfo } from "@/data/workflowApi";
import { usePermissions } from "@/composables/usePermissions";
import { useStockEntryPurposes } from "@/composables/useStockEntryPurposes";
import { useSessionStore } from "@/stores/session";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({ projectId: { type: String, required: true } });
const router = useRouter();
const route = useRoute();
const session = useSessionStore();
const { canCreate, canSubmit } = usePermissions();
const { canCreatePurpose } = useStockEntryPurposes();

const canRecord = computed(
	() => canCreatePurpose("Material Issue") && canCreate("materialConsumption")
);
// The screen opens on my past entries; ?new=1 is the form (only for someone who may record one).
const creating = computed(() => route.query.new === "1" && canRecord.value);
const projectLabel = computed(() => projectName(props.projectId) || props.projectId);

// ---- the site store's stock ------------------------------------------------------
const storeName = ref("");
const stock = ref([]); // [{ item_code, item_name, available, uom }]
const stockLoaded = ref(false);
let stockReq = 0;
async function loadStock() {
	const my = ++stockReq;
	stockLoaded.value = false;
	try {
		const res = await getSiteStock(props.projectId);
		if (my !== stockReq) return;
		storeName.value = res.warehouse || "";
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
const lines = ref([]); // { item_code, item_name, uom, available, qty }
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
		available: Number(r.available) || 0,
		qty: 0,
	});
	search.value = "";
}
function removeLine(l) {
	lines.value = lines.value.filter((x) => x !== l);
}
const issueQty = (l) => Math.min(Number(l.qty) || 0, l.available);
const leftAfter = (l) => Math.max(0, l.available - issueQty(l));

const chosen = computed(() =>
	lines.value
		.filter((l) => issueQty(l) > 0)
		.map((l) => ({ item_code: l.item_code, qty: issueQty(l), uom: l.uom }))
);
const error = ref("");
const busy = ref(false);
// A draft saved by an attempt whose posting failed: a retry updates it instead of filing another.
let draftName = null;

function resetForm() {
	costCode.value = null;
	lines.value = [];
	search.value = "";
	error.value = "";
	draftName = null;
}

async function submit() {
	if (!chosen.value.length || busy.value) return;
	error.value = "";
	busy.value = true;
	try {
		const res = await saveMaterialConsumption({
			name: draftName || undefined,
			project: props.projectId,
			cost_code: costCode.value,
			items: chosen.value,
		});
		draftName = res.name;
		// Post it when this person may and no workflow owns Stock Entry's submit; otherwise it stays
		// a draft, as the desktop form leaves it.
		let post = canSubmit("materialConsumption");
		if (post) {
			const info = await getWorkflowInfo("Stock Entry");
			post = !info.active;
		}
		if (post) {
			try {
				await submitMaterialConsumption(res.name);
			} catch (err) {
				error.value = __(
					"That could not be recorded. Check the quantities against what is in stock. {0}",
					[err.message]
				);
				return;
			}
			showToast(__("Material consumption {0} recorded", [res.name]));
		} else {
			showToast(__("Material consumption {0} saved as a draft", [res.name]));
		}
		resetForm();
		router.replace({ path: route.path }); // back to my entries, the new one on top
	} catch (err) {
		error.value = err.message;
	} finally {
		busy.value = false;
	}
}

// ---- my past entries on this project ------------------------------------------------
// A page at a time through the desktop's own list endpoint, which already pages (start,
// page_length) and counts (total_count); has_more follows from the two.
const list = usePagedList(async ({ start, page_length }) => {
	const res = await listMaterialConsumption({
		project: props.projectId,
		filters: JSON.stringify([["owner", "=", session.user]]),
		start,
		page_length,
	});
	const rows = res.rows || [];
	const total = res.total_count || 0;
	return { rows, total, has_more: start + rows.length < total };
});
const { rows: past, total, hasMore, loading, loadingMore } = list;
watch(list.error, (msg) => msg && showToast(msg, "error"));
watch(
	() => [props.projectId, creating.value],
	([, isNew]) => {
		if (isNew) {
			resetForm();
			loadStock();
		} else {
			list.load();
		}
	},
	{ immediate: true }
);

const STATE = { 0: "Draft", 1: "Submitted", 2: "Cancelled" };
const pastRows = computed(() =>
	past.value.map((c) => {
		const items = c.items || [];
		const first = items[0];
		const st = STATE[c.docstatus] || "Draft";
		let headline = c.name;
		if (first) {
			const one = `${first.label} · ${first.qty} ${first.uom || ""}`.trim();
			headline = items.length > 1 ? __("{0} and {1} more", [one, items.length - 1]) : one;
		}
		return {
			key: c.name,
			headline,
			subs: [
				`${c.name} · ${fmtDate(c.posting_date)}`,
				c.cost_code_label ? __("Cost code {0}", [c.cost_code_label]) : "",
			],
			pill: __(st),
			pillClass:
				st === "Cancelled"
					? "bg-danger-50 text-danger-700"
					: st === "Draft"
					? "bg-warning-50 text-warning-700"
					: "bg-success-50 text-success-700",
		};
	})
);

const formContext = computed(() => [
	{ label: __("Project"), value: projectLabel.value },
	...(storeName.value ? [{ label: __("From"), value: storeName.value }] : []),
]);
const primaryLabel = computed(() => {
	const n = chosen.value.length;
	if (!n) return __("Add an item used");
	return n === 1 ? __("Record 1 item") : __("Record {0} items", [n]);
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
	<FieldRecordList
		v-if="!creating"
		:title="__('My material consumption')"
		:rows="pastRows"
		:loading="loading"
		:total="total"
		:has-more="hasMore"
		:loading-more="loadingMore"
		@more="list.loadMore"
		:new-label="__('+ New material consumption')"
		:can-create="canRecord"
		:empty-title="__('No consumption from you on this project')"
		:empty-text="__('Material you take from the site store and use is listed here.')"
	/>
	<FieldForm
		v-else
		:context="formContext"
		:primary-label="primaryLabel"
		:disabled="!chosen.length"
		:busy="busy"
		@submit="submit"
	>
		<p v-if="error" class="bg-danger-50 rounded-2xl px-4 py-3 text-sm text-danger-700">
			{{ error }}
		</p>

		<p v-if="!stockLoaded" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
		<template v-else-if="stock.length">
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
							class="w-full flex items-center gap-2 px-4 py-3 min-h-[52px] text-left bg-white border-b border-ink-100 last:border-0 active:bg-brand-50"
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
						:model-value="Number(l.qty) || 0"
						:min="0"
						:max="l.available"
						:step="1"
						:unit="l.uom ? ' ' + l.uom : ''"
						compact
						@update:model-value="(v) => (l.qty = v)"
					/>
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

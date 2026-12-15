<script setup>
// "Something arrived without a PO" (prototype SiteUnmatchedReceiptView, S231). Capture who
// delivered, what arrived and a photo; it becomes a DRAFT Purchase Receipt on the project for the
// office to link or raise the paperwork and post. A site user never resolves a document mismatch.
// A receipt needs a real supplier and real items, so the two inputs suggest the matching ones and
// the person taps one (the prototype took free text).
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import FieldForm from "../components/FieldForm.vue";
import FieldStepper from "../components/FieldStepper.vue";
import FieldPhotoStrip from "../components/FieldPhotoStrip.vue";
import { uploadSitePhotos } from "../photos";
import { projectName } from "../useProjectName";
import { captureUnmatchedDelivery, searchDeliveryMasters } from "@/data/fieldDeliveriesApi";
import { usePermissions } from "@/composables/usePermissions";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

const props = defineProps({ projectId: { type: String, required: true } });
const router = useRouter();
const { canCreate } = usePermissions();

const supplierText = ref("");
const supplier = ref(null); // { value, label } once tapped
const supplierHits = ref([]);
const supplierMore = ref(false); // more matched than shown: keep typing to narrow
const newItem = ref("");
const itemHits = ref([]);
const itemMore = ref(false);
const lines = ref([]);
const photos = ref([]);
const busy = ref(false);

// Suggest as the person types, a moment after they stop. The server offers at most 10 matches
// and says when there are more, so the screen asks for more letters instead of hiding the rest.
function suggester(text, doctype, hits, more, skip) {
	let timer = null;
	let seq = 0;
	watch(text, (txt) => {
		clearTimeout(timer);
		const mine = ++seq;
		if (!txt.trim() || skip()) {
			hits.value = [];
			more.value = false;
			return;
		}
		timer = setTimeout(async () => {
			try {
				const res = await searchDeliveryMasters(doctype, txt.trim());
				if (mine !== seq) return; // an answer to an older search
				hits.value = res?.rows || [];
				more.value = Boolean(res?.has_more);
			} catch (err) {
				hits.value = [];
				more.value = false;
				showToast(err.message, "error");
			}
		}, 250);
	});
}
suggester(
	supplierText,
	"Supplier",
	supplierHits,
	supplierMore,
	() => supplier.value?.label === supplierText.value
);
suggester(newItem, "Item", itemHits, itemMore, () => false);

watch(supplierText, (txt) => {
	if (supplier.value && txt !== supplier.value.label) supplier.value = null;
});
function pickSupplier(hit) {
	supplier.value = hit;
	supplierText.value = hit.label;
	supplierHits.value = [];
}

function addLine(hit = itemHits.value[0]) {
	if (!hit) return;
	if (!lines.value.find((l) => l.item_code === hit.value))
		lines.value.push({
			item_code: hit.value,
			label: hit.label,
			uom: hit.uom || "",
			whole_number: !!hit.whole_number,
			qty: 1,
		});
	newItem.value = "";
	itemHits.value = [];
}
function removeLine(code) {
	lines.value = lines.value.filter((l) => l.item_code !== code);
}

const mayRecord = computed(() => canCreate("purchaseReceipt"));
const canSubmit = computed(
	() => mayRecord.value && !!supplier.value && lines.value.some((l) => l.qty > 0)
);
const blockNote = computed(() => (mayRecord.value ? "" : __("You may not record a delivery.")));

async function submit() {
	if (!canSubmit.value || busy.value) return;
	busy.value = true;
	let rec;
	try {
		rec = await captureUnmatchedDelivery({
			project: props.projectId,
			supplier: supplier.value.value,
			items: lines.value.map((l) => ({ item_code: l.item_code, qty: l.qty })),
		});
	} catch (err) {
		showToast(err.message, "error");
		busy.value = false;
		return;
	}
	if (photos.value.length) {
		try {
			await uploadSitePhotos(photos.value, "Purchase Receipt", rec.name);
		} catch {
			showToast(__("The receipt was saved, but its photos did not upload."), "error");
		}
	}
	busy.value = false;
	showToast(__("Captured — the office will resolve it"));
	router.push(`/p/${encodeURIComponent(props.projectId)}/deliveries`);
}

const inputCls =
	"w-full h-12 px-4 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400";
const hitCls =
	"w-full text-start px-4 min-h-[44px] text-base text-ink-800 active:bg-ink-50 border-t border-ink-100 first:border-t-0";
</script>

<template>
	<FieldForm
		:context="[{ label: __('Project'), value: projectName(projectId) || projectId }]"
		:primary-label="__('Capture for office review')"
		:disabled="!canSubmit"
		:busy="busy"
		:block-note="blockNote"
		@submit="submit"
	>
		<div class="bg-warning-50 rounded-2xl px-4 py-3 text-sm text-warning-700">
			{{
				__(
					"No PO matches this delivery. Capture what arrived — the office links or raises the paperwork."
				)
			}}
		</div>

		<div>
			<label class="block text-sm font-medium text-ink-700 mb-2">{{
				__("Supplier name")
			}}</label>
			<input
				v-model="supplierText"
				type="text"
				:placeholder="__('Who delivered?')"
				:class="inputCls"
				autocomplete="off"
			/>
			<div
				v-if="supplierHits.length"
				class="mt-1 border border-ink-200 rounded-xl overflow-hidden"
			>
				<button
					v-for="h in supplierHits"
					:key="h.value"
					type="button"
					:class="hitCls"
					@click="pickSupplier(h)"
				>
					{{ h.label }}
				</button>
			</div>
			<p v-if="supplierHits.length && supplierMore" class="mt-1 px-1 text-xs text-ink-500">
				{{ __("Keep typing to narrow") }}
			</p>
		</div>

		<div>
			<label class="block text-sm font-medium text-ink-700 mb-2">{{
				__("What arrived")
			}}</label>
			<div class="flex gap-2">
				<input
					v-model="newItem"
					type="text"
					:placeholder="__('Item…')"
					:class="inputCls"
					class="flex-1"
					autocomplete="off"
					@keyup.enter="addLine()"
				/>
				<button
					type="button"
					class="h-12 px-4 rounded-xl border border-ink-200 text-base text-ink-700 active:bg-ink-50 disabled:opacity-40"
					:disabled="!itemHits.length"
					@click="addLine()"
				>
					{{ __("Add") }}
				</button>
			</div>
			<div
				v-if="itemHits.length"
				class="mt-1 border border-ink-200 rounded-xl overflow-hidden"
			>
				<button
					v-for="h in itemHits"
					:key="h.value"
					type="button"
					:class="hitCls"
					@click="addLine(h)"
				>
					{{ h.label }}
					<span v-if="h.label !== h.value" class="text-sm text-ink-400"
						>· {{ h.value }}</span
					>
				</button>
			</div>
			<p v-if="itemHits.length && itemMore" class="mt-1 px-1 text-xs text-ink-500">
				{{ __("Keep typing to narrow") }}
			</p>
			<div v-if="lines.length" class="space-y-3 mt-3">
				<div
					v-for="l in lines"
					:key="l.item_code"
					class="border border-ink-200 rounded-2xl px-4 py-3"
				>
					<div class="flex items-center justify-between gap-2 mb-2">
						<span class="text-base font-medium text-ink-900 min-w-0">{{
							l.label
						}}</span>
						<button
							type="button"
							class="text-sm text-danger-600 flex-shrink-0 min-h-[44px] px-2"
							@click="removeLine(l.item_code)"
						>
							{{ __("Remove") }}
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
				</div>
			</div>
		</div>

		<div>
			<label class="block text-sm font-medium text-ink-700 mb-2">{{
				__("Photo of the delivery")
			}}</label>
			<FieldPhotoStrip v-model="photos" :label="__('Capture photo')" />
		</div>
	</FieldForm>
</template>

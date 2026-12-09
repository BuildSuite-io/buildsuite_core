<script setup>
// Confirm a delivery against a purchase order (prototype SiteReceiptView, S231). Lines arrive
// PRE-FILLED with what is still to come on each; the stepper sets what actually landed. The
// receipt is built as the desk's save_purchase_receipt builds one (the PO's supplier, project,
// company and the project's store; api.field_deliveries.confirm_delivery, which the site team may
// use without reading purchase orders on the desk), then posted when the person may submit
// receipts, as the prototype posts a confirmed delivery. Challan photos attach to the receipt first.
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import FieldForm from "../components/FieldForm.vue";
import FieldStepper from "../components/FieldStepper.vue";
import FieldPhotoStrip from "../components/FieldPhotoStrip.vue";
import { uploadSitePhotos } from "../photos";
import { projectName } from "../useProjectName";
import { submitPurchaseReceipt } from "@/data/procurementApi";
import { confirmFieldDelivery, getFieldDelivery } from "@/data/fieldDeliveriesApi";
import { usePermissions } from "@/composables/usePermissions";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	projectId: { type: String, required: true },
	poId: { type: String, required: true },
});
const router = useRouter();
const { canCreate, canSubmit } = usePermissions();

const po = ref(null);
const loaded = ref(false);
const lines = ref([]);
const photos = ref([]);
const busy = ref(false);

async function load() {
	loaded.value = false;
	po.value = null;
	try {
		const order = await getFieldDelivery(props.poId);
		// An order of another project is not this project's delivery.
		if (order.project === props.projectId) {
			po.value = order;
			// Still to come on a line = ordered less what posted receipts already brought.
			lines.value = (order.items || []).map((it) => ({
				key: it.name,
				item_code: it.item_code,
				label: it.item_name || it.item_code,
				uom: it.uom || "",
				ordered: Number(it.qty) || 0,
				remaining: Number(it.remaining) || 0,
				receivedQty: Number(it.remaining) || 0,
			}));
		}
	} catch {
		po.value = null;
	} finally {
		loaded.value = true;
	}
}
watch(() => props.poId, load, { immediate: true });

// Nothing is received against an order on hold or closed (ERPNext refuses it); say so instead of
// a Confirm button that does nothing.
const blocked = computed(() => !!po.value?.blocked);
const mayRecord = computed(() => canCreate("purchaseReceipt"));
const canConfirm = computed(
	() => mayRecord.value && !blocked.value && lines.value.some((l) => l.receivedQty > 0)
);
const blockNote = computed(() =>
	po.value && !mayRecord.value ? __("You may not record a delivery.") : ""
);

const context = computed(() => [
	{ label: __("Supplier"), value: po.value.supplier_name || po.value.supplier },
	{ label: __("PO"), value: po.value.name },
	{
		label: __("Project"),
		value: po.value.project_name || projectName(props.projectId) || props.projectId,
	},
	{
		label: __("Expected"),
		value: po.value.schedule_date ? fmtDate(po.value.schedule_date) : "—",
	},
]);

async function submit() {
	if (!canConfirm.value || busy.value) return;
	busy.value = true;
	let pr;
	try {
		pr = await confirmFieldDelivery({
			purchase_order: po.value.name,
			items: lines.value
				.filter((l) => l.receivedQty > 0)
				.map((l) => ({
					item_code: l.item_code,
					received_qty: Number(l.receivedQty),
					purchase_order_item: l.key,
				})),
		});
	} catch (err) {
		showToast(err.message, "error");
		busy.value = false;
		return;
	}
	if (photos.value.length) {
		try {
			await uploadSitePhotos(photos.value, "Purchase Receipt", pr.name);
		} catch {
			showToast(__("The receipt was saved, but its photos did not upload."), "error");
		}
	}
	if (canSubmit("purchaseReceipt")) {
		try {
			await submitPurchaseReceipt(pr.name);
		} catch (err) {
			// The receipt stays a draft for the office to post.
			showToast(__("{0} is saved as a draft: {1}", [pr.name, err.message]), "error");
			busy.value = false;
			router.push(`/p/${encodeURIComponent(props.projectId)}/deliveries`);
			return;
		}
	}
	busy.value = false;
	showToast(__("Delivery confirmed — {0}", [pr.name]));
	router.push(`/p/${encodeURIComponent(props.projectId)}/deliveries`);
}
</script>

<template>
	<FieldForm
		v-if="po"
		:context="context"
		:primary-label="__('Confirm receipt')"
		:disabled="!canConfirm"
		:busy="busy"
		:block-note="blockNote"
		@submit="submit"
	>
		<div
			v-if="blocked"
			class="rounded-2xl border border-warning-200 bg-warning-50 px-4 py-3 text-base text-ink-700"
			data-field-po-blocked
		>
			<template v-if="po.status === 'On Hold'">{{
				__(
					"This order is on hold. Nothing can be received against it until the office resumes it."
				)
			}}</template>
			<template v-else>{{
				__("This order is closed. Nothing more is received against it.")
			}}</template>
		</div>
		<div class="space-y-3">
			<div
				v-for="l in lines"
				:key="l.key"
				class="border border-ink-200 rounded-2xl px-4 py-3"
			>
				<div class="text-base font-medium text-ink-900">{{ l.label }}</div>
				<div class="text-sm text-ink-500 mb-2 tabular-nums">
					{{ __("Ordered {0} {1} · {2} pending", [l.ordered, l.uom, l.remaining]) }}
				</div>
				<FieldStepper
					v-model="l.receivedQty"
					:min="0"
					:step="1"
					:unit="l.uom ? ' ' + l.uom : ''"
					compact
				/>
			</div>
		</div>

		<div>
			<label class="block text-sm font-medium text-ink-700 mb-2">{{
				__("Challan / delivery photos")
			}}</label>
			<FieldPhotoStrip v-model="photos" :label="__('Capture challan')" />
		</div>
	</FieldForm>
	<div v-else-if="loaded" class="px-4 py-10 text-center text-base text-ink-500">
		{{ __("Purchase order not found.") }}
	</div>
	<p v-else class="px-4 py-5 text-sm text-ink-500">{{ __("Loading…") }}</p>
</template>

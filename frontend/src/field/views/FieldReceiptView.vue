<script setup>
// Confirm a delivery against a purchase order (prototype SiteReceiptView, S231). Lines arrive
// PRE-FILLED with what is still to come on each; the stepper sets what actually landed. The
// receipt is built as the desk's save_purchase_receipt builds one (the PO's supplier, project,
// company and the project's store; api.field_deliveries.confirm_delivery, with the person's own
// permission, as on the desk), then posted when the person may submit
// receipts, as the prototype posts a confirmed delivery. Challan photos attach to the receipt first.
//
// A line takes no more than ERPNext allows (the server's `receivable`: the ordered quantity plus
// the over-receipt allowance, less what is received), so the stepper stops there and says "up to
// N". ERPNext limits stock items only, and not someone with the over-receive role: the server
// sends no limit then, and the stepper has no cap. A line already fully received is shown as
// received and cannot be changed. The server refuses anything over the limit too.
// Someone who may not record a receipt (e.g. the project manager, who reads deliveries) sees the
// order's lines read-only: no steppers, photos or Confirm button.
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
			lines.value = (order.items || []).map((it) => {
				const remaining = Number(it.remaining) || 0;
				// null = no limit (the person may over-receive); 0 = nothing more.
				const max = it.receivable == null ? Infinity : Number(it.receivable) || 0;
				return {
					key: it.name,
					item_code: it.item_code,
					label: it.item_name || it.item_code,
					uom: it.uom || "",
					whole_number: !!it.whole_number,
					ordered: Number(it.qty) || 0,
					remaining,
					max,
					locked: max <= 0,
					receivedQty: Math.min(remaining, max),
				};
			});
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
		:read-only="!mayRecord"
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
				<div class="flex items-start gap-2">
					<div class="flex-1 min-w-0 text-base font-medium text-ink-900">
						{{ l.label }}
					</div>
					<span
						v-if="l.locked"
						class="text-xs px-2.5 py-1 rounded-full whitespace-nowrap bg-success-50 text-success-700"
						data-field-line-received
						>{{ __("Received") }}</span
					>
				</div>
				<div class="text-sm text-ink-500 mb-2 tabular-nums">
					{{ __("Ordered {0} {1} · {2} pending", [l.ordered, l.uom, l.remaining]) }}
				</div>
				<fieldset
					v-if="mayRecord"
					:disabled="l.locked || blocked"
					:class="l.locked || blocked ? 'opacity-50' : ''"
					data-field-line-stepper
				>
					<FieldStepper
						v-model="l.receivedQty"
						:min="0"
						:max="l.max"
						:step="1"
						:whole="l.whole_number"
						:unit="l.uom ? ' ' + l.uom : ''"
						compact
					/>
				</fieldset>
				<p
					v-if="mayRecord && !l.locked && l.max !== Infinity"
					class="mt-1 text-xs text-ink-500 text-center tabular-nums"
				>
					{{ __("up to {0} {1}", [l.max, l.uom]) }}
				</p>
			</div>
		</div>

		<div v-if="mayRecord">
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

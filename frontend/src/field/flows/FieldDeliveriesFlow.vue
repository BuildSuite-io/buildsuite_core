<script setup>
// Deliveries (prototype SiteDeliveriesFlow, S231). Confirm, don't construct: the project's open
// purchase orders show as cards (the ones the project home's tile counts); tapping one opens the
// receipt screen with its lines pre-filled. The person never picks a supplier or an order. Orders
// on hold or closed are not deliveries to confirm.
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import FieldWorkCard from "../components/FieldWorkCard.vue";
import { projectName, rememberProject } from "../useProjectName";
import { getFieldDeliveries } from "@/data/fieldDeliveriesApi";
import { usePermissions } from "@/composables/usePermissions";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({ projectId: { type: String, required: true } });
const router = useRouter();
const { canCreate } = usePermissions();

const data = ref(null);
const error = ref("");
const today = new Date().toISOString().slice(0, 10);

async function load() {
	error.value = "";
	try {
		data.value = await getFieldDeliveries(props.projectId);
		rememberProject(data.value.project, data.value.project_name);
	} catch (err) {
		error.value = err.message;
	}
}
watch(() => props.projectId, load, { immediate: true });

const title = computed(() => data.value?.project_name || projectName(props.projectId));
const orders = computed(() => data.value?.orders || []);
const base = computed(() => `/p/${encodeURIComponent(props.projectId)}/deliveries`);

function subs(po) {
	const n = po.item_count || 0;
	const count = n === 1 ? __("1 item") : __("{0} items", [n]);
	return [
		[count, po.first_item].filter(Boolean).join(" · "),
		po.schedule_date
			? __("Expected {0}", [fmtDate(po.schedule_date)])
			: __("No expected date"),
	];
}
function pill(po) {
	if (po.schedule_date && po.schedule_date < today)
		return { text: __("Overdue"), cls: "bg-danger-50 text-danger-700" };
	if (po.per_received > 0)
		return {
			text: __("{0}% in", [Math.round(po.per_received)]),
			cls: "bg-info-50 text-info-700",
		};
	return { text: __("Expected"), cls: "bg-ink-100 text-ink-700" };
}
</script>

<template>
	<div class="px-4 py-5">
		<p class="text-sm text-ink-500 mb-3">{{ title }}</p>

		<p v-if="error" class="text-sm text-danger-700">{{ error }}</p>
		<p v-else-if="!data" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
		<div v-else-if="orders.length" class="grid gap-2 md:grid-cols-2">
			<FieldWorkCard
				v-for="po in orders"
				:key="po.name"
				:headline="po.supplier_name"
				:subs="subs(po)"
				:pill="pill(po).text"
				:pill-class="pill(po).cls"
				icon="procurement"
				@click="router.push(`${base}/${encodeURIComponent(po.name)}`)"
			/>
		</div>
		<div v-else class="bg-ink-50 rounded-2xl px-4 py-10 text-center">
			<p class="text-base font-medium text-ink-900">{{ __("Nothing on the way") }}</p>
			<p class="mt-1 text-sm text-ink-600">
				{{
					__(
						"Open purchase orders for this project appear here when the office places them."
					)
				}}
			</p>
		</div>

		<!-- escape hatch: never make the site user resolve a mismatch -->
		<button
			v-if="canCreate('purchaseReceipt')"
			type="button"
			class="w-full mt-4 px-4 py-3.5 min-h-[56px] rounded-2xl border-2 border-dashed border-ink-200 text-base text-ink-600 active:bg-ink-50 text-left"
			@click="router.push(`${base}/new`)"
		>
			{{ __("Something arrived without a PO →") }}
			<span class="block text-sm text-ink-400 mt-0.5">{{
				__("Capture it — the office will resolve the paperwork.")
			}}</span>
		</button>
	</div>
</template>

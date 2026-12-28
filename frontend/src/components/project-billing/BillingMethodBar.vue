<script setup>
// The top of a project's Billing tab: how the client is billed, and changing it. The server refuses
// a method that leaves out what is already billed.
import { computed, ref } from "vue";
import ClaimDialog from "@/components/client-bill/ClaimDialog.vue";
import ChoiceCards from "@/components/desk/ChoiceCards.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import { setBillingMethod } from "@/data/projectBillingApi";
import { fmtINR, fmtNumber } from "@/utils/format";
import { billingMethod, billingMethods, BOTH } from "@/utils/projectBilling";
import { __ } from "@/utils/translate";

const props = defineProps({
	projectId: { type: String, required: true },
	billing: { type: Object, required: true },
});
const emit = defineEmits(["update"]);

const method = computed(() => billingMethod(props.billing.method));
const note = computed(() => {
	if (props.billing.method !== BOTH) return method.value?.sub;
	const { stages, claims, percent } = props.billing.split;
	if (!stages) return __("No payment stages yet, so claims bill the full value of the work.");
	if (!claims)
		return __("The payment stages cover the whole contract, so nothing is left to claim.");
	return __(
		"{0} in payment stages, {1} by claims. {2}% comes off each claim, so the same work is not billed twice.",
		[fmtINR(stages), fmtINR(claims), fmtNumber(percent)],
	);
});

const open = ref(false);
const pick = ref("");
const notice = ref("");
const saving = ref(false);
function start() {
	pick.value = props.billing.method || "";
	notice.value = "";
	open.value = true;
}
async function set(key) {
	saving.value = true;
	notice.value = "";
	try {
		emit("update", await setBillingMethod(props.projectId, key));
		open.value = false;
	} catch (err) {
		notice.value = err.message;
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<div data-test="billing-method">
		<div class="border border-ink-200 rounded-lg px-4 py-3">
			<div v-if="method" class="flex items-start justify-between gap-3">
				<div class="min-w-0">
					<div class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("How this project is billed") }}
					</div>
					<div class="text-sm font-semibold text-ink-900 mt-0.5">{{ method.label }}</div>
					<div class="text-xs text-ink-600 mt-0.5 leading-relaxed">{{ note }}</div>
				</div>
				<button
					v-if="billing.can.change_method"
					type="button"
					class="text-xs px-3 py-1.5 border border-ink-200 rounded-md bg-white hover:bg-ink-50 text-ink-700 shrink-0"
					data-test="change-billing-method"
					@click="start"
				>
					{{ __("Change") }}
				</button>
			</div>
			<template v-else-if="billing.can.change_method">
				<ChoiceCards
					:label="__('How is this project billed?')"
					:options="billingMethods()"
					model-value=""
					@update:model-value="set"
				/>
				<p v-if="notice" class="text-xs text-danger-700 mt-2">{{ notice }}</p>
			</template>
			<p v-else class="text-sm text-ink-600">
				{{
					__(
						"How this project is billed has not been chosen yet. The project manager can choose it here.",
					)
				}}
			</p>
		</div>

		<div
			v-if="billing.overlap.length"
			class="bg-warning-50 border border-warning-200 rounded-md px-3 py-2 mt-3 text-xs text-ink-900 leading-relaxed"
			data-test="billing-overlap"
		>
			{{ __("Billed separately:") }}
			<template v-for="(o, i) in billing.overlap" :key="o.name"
				><template v-if="i">, </template
				><DeskLink :to="`/projects/${encodeURIComponent(o.name)}#billing`">{{
					o.project_name
				}}</DeskLink>
				({{ billingMethod(o.method).label }})</template
			>.
			{{ __("Check that the same work is not billed in both.") }}
		</div>

		<ClaimDialog
			v-if="open"
			wide
			:title="__('Change how this project is billed')"
			@close="open = false"
		>
			<ChoiceCards
				v-model="pick"
				:label="__('How is this project billed?')"
				:options="billingMethods()"
			/>
			<p v-if="notice" class="text-xs text-danger-700 mt-3 leading-relaxed">{{ notice }}</p>
			<template #action>
				<button
					type="button"
					class="desk-save-btn"
					data-test="save-billing-method"
					:disabled="saving"
					@click="set(pick)"
				>
					{{ __("Save") }}
				</button>
			</template>
		</ClaimDialog>
	</div>
</template>

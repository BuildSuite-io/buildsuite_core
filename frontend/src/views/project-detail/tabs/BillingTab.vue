<script setup>
// The project's Billing tab: the contract value and the quotation or tender it comes from, how the
// client is billed, then the payment stages and the claims. Each shows when the project is billed
// that way, or when something of it is already on the project.
import { computed, ref, watch } from "vue";
import ClaimDialog from "@/components/client-bill/ClaimDialog.vue";
import ProjectClaimsPanel from "@/components/client-bill/ProjectClaimsPanel.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import BillingMethodBar from "@/components/project-billing/BillingMethodBar.vue";
import PaymentStages from "@/components/project-billing/PaymentStages.vue";
import {
	addOfferTermsToProject,
	getProjectBilling,
	setContractValue,
} from "@/data/projectBillingApi";
import { showToast } from "@/utils/appToast";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({ projectId: { type: String, required: true } });

const billing = ref(null);
const error = ref("");
const saving = ref(false);
async function load() {
	billing.value = null;
	error.value = "";
	try {
		billing.value = await getProjectBilling(props.projectId);
	} catch (err) {
		error.value = err.message;
	}
}
watch(() => props.projectId, load, { immediate: true });
const offerPath = computed(
	() =>
		`/${billing.value?.offer_type === "Quotation" ? "quotations" : "tenders"}/${
			billing.value?.offer
		}`,
);
const showStages = computed(
	() => billing.value.uses_stages || billing.value.milestones.length > 0,
);
const showClaims = computed(() => billing.value.uses_claims || billing.value.claims_on_project);
// What a claim can be raised for changes with the method and the stages' share.
const claimsKey = computed(
	() => `${props.projectId}:${billing.value.method}:${billing.value.split.percent}`,
);

async function addTerms() {
	saving.value = true;
	try {
		billing.value = await addOfferTermsToProject(props.projectId);
		showToast(__("Payment terms added"), "success");
	} catch (err) {
		showToast(err.message, "error");
	} finally {
		saving.value = false;
	}
}

const newValue = ref(null); // the contract value being typed; null: window closed
const notice = ref("");
async function saveValue() {
	saving.value = true;
	notice.value = "";
	try {
		billing.value = await setContractValue(props.projectId, Number(newValue.value) || 0);
		newValue.value = null;
	} catch (err) {
		notice.value = err.message;
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<div class="space-y-5" data-test="billing-tab">
		<p v-if="error" class="text-sm text-ink-600 py-6">{{ error }}</p>
		<p v-else-if="!billing" class="text-sm text-ink-500 py-6">{{ __("Loading…") }}</p>
		<template v-else>
			<div class="flex flex-wrap items-baseline gap-x-6 gap-y-1">
				<div>
					<span class="text-xs text-ink-500">{{
						__("Contract value, before tax")
					}}</span>
					<span class="block text-xl font-semibold text-ink-900 tabular-nums">{{
						fmtINR(billing.contract_value)
					}}</span>
				</div>
				<div v-if="billing.offer" class="text-xs text-ink-600">
					{{ __("From") }}
					<DeskLink :to="offerPath">{{ billing.offer }}</DeskLink>
				</div>
				<button
					v-if="billing.can.change_terms"
					type="button"
					class="text-xs text-brand-700 hover:underline"
					data-test="edit-contract-value"
					@click="newValue = billing.contract_value"
				>
					{{ __("Edit") }}
				</button>
			</div>

			<BillingMethodBar
				:project-id="projectId"
				:billing="billing"
				@update="(v) => (billing = v)"
			/>

			<div
				v-if="billing.terms_to_add.length"
				class="bg-info-50 border border-info-200 rounded-md px-3 py-2.5 flex flex-wrap items-center justify-between gap-3"
				data-test="terms-to-add"
			>
				<span class="text-xs text-ink-900 flex-1 min-w-[14rem]">{{
					__(
						"{0} has {1} payment milestone(s) that are not on this project yet. The contract value stays the same.",
						[billing.offer, billing.terms_to_add.length],
					)
				}}</span>
				<button
					v-if="billing.can.change_terms"
					type="button"
					class="desk-save-btn text-xs"
					:disabled="saving"
					@click="addTerms"
				>
					{{ __("Add the payment terms") }}
				</button>
			</div>

			<PaymentStages
				v-if="showStages"
				:project-id="projectId"
				:billing="billing"
				@update="(v) => (billing = v)"
			/>
			<ProjectClaimsPanel
				v-if="showClaims"
				:key="claimsKey"
				:project-id="projectId"
				:billed-by-claims="billing.uses_claims"
			/>
		</template>

		<ClaimDialog
			v-if="newValue !== null"
			:title="__('Contract value')"
			@close="newValue = null"
		>
			<DeskField
				:label="__('Contract value, before tax')"
				:hint="__('Payment stages not invoiced yet follow it.')"
			>
				<DeskInput v-model="newValue" type="number" :min="0" step="any" />
			</DeskField>
			<p v-if="notice" class="text-xs text-danger-700 mt-2">{{ notice }}</p>
			<template #action>
				<button
					type="button"
					class="desk-save-btn"
					data-test="save-contract-value"
					:disabled="saving"
					@click="saveValue"
				>
					{{ __("Save") }}
				</button>
			</template>
		</ClaimDialog>
	</div>
</template>

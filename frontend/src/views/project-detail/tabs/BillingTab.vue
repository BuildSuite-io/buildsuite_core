<script setup>
// The project's Billing tab: what the client pays (the contract value and the quotation or tender
// it comes from) and the agreed payment terms, with those left out when the project was made.
import { computed, ref, watch } from "vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import ProjectClaimsPanel from "@/components/client-bill/ProjectClaimsPanel.vue";
import PaymentTerms from "@/components/project-setup/PaymentTerms.vue";
import { addOfferTermsToProject, getProjectBilling } from "@/data/offerProjectApi";
import { showToast } from "@/utils/appToast";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({ projectId: { type: String, required: true } });

const billing = ref(null);
const error = ref("");
const saving = ref(false);
async function load() {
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
		}`
);
async function addTerms() {
	saving.value = true;
	try {
		await addOfferTermsToProject(props.projectId);
		await load();
		showToast(__("Payment terms added"), "success");
	} catch (err) {
		showToast(err.message, "error");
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
			</div>

			<ProjectClaimsPanel :project-id="projectId" />

			<section>
				<h3 class="text-sm font-semibold text-ink-900 mb-2">{{ __("Payment terms") }}</h3>
				<PaymentTerms v-if="billing.milestones.length" :milestones="billing.milestones" />
				<div
					v-else-if="billing.terms_to_add.length"
					class="bg-info-50 border border-info-200 rounded-md px-3 py-2.5 flex flex-wrap items-center justify-between gap-3"
					data-test="terms-to-add"
				>
					<span class="text-xs text-ink-900 flex-1 min-w-[14rem]">{{
						__(
							"{0} has {1} payment milestone(s) that are not on this project yet. The contract value stays the same.",
							[billing.offer, billing.terms_to_add.length]
						)
					}}</span>
					<button
						v-if="billing.can_change"
						type="button"
						class="desk-save-btn text-xs"
						:disabled="saving"
						@click="addTerms"
					>
						{{ __("Add the payment terms") }}
					</button>
				</div>
				<p v-else class="text-sm text-ink-600">
					{{ __("No payment terms on this project.") }}
				</p>
			</section>
		</template>
	</div>
</template>

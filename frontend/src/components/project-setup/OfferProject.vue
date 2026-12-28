<script setup>
// A won quotation or tender creates its project here, or links to the one its estimate already
// made. The server's plan says which, and the actions refuse the same way.
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import ChoiceCards from "@/components/desk/ChoiceCards.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import BillingMethodChoice from "@/components/project-setup/BillingMethodChoice.vue";
import PaymentTermsChoice from "@/components/project-setup/PaymentTermsChoice.vue";
import ProjectFields from "@/components/project-setup/ProjectFields.vue";
import WorkFromEstimate from "@/components/project-setup/WorkFromEstimate.vue";
import { usePermissions } from "@/composables/usePermissions";
import {
	createProjectFromOffer,
	linkOfferToProject,
	offerProjectPlan,
} from "@/data/offerProjectApi";
import { showToast } from "@/utils/appToast";
import { fmtINR } from "@/utils/format";
import { workToAdd, workToAddLabel } from "@/utils/projectSetup";
import { __ } from "@/utils/translate";

const props = defineProps({
	doctype: { type: String, required: true }, // "Quotation" | "BuildSuite Tenders"
	name: { type: String, required: true },
	// Changes when the document does (its modified time), to ask again.
	version: { type: String, default: "" },
});
// done: the document now has its project; the page reads it again.
const emit = defineEmits(["done"]);
const router = useRouter();
const { canCreate, canEdit } = usePermissions();

const isTender = computed(() => props.doctype !== "Quotation");
const plan = ref(null);
watch(
	() => [props.doctype, props.name, props.version],
	async () => {
		try {
			plan.value = await offerProjectPlan(props.doctype, props.name);
		} catch {
			plan.value = null; // no banner; the page itself says what went wrong
		}
	},
	{ immediate: true },
);
const mode = computed(() => plan.value?.mode);
const estimate = computed(() => plan.value?.estimate || null);
const groups = computed(() => estimate.value?.groups || []);
const mayAct = computed(() => (mode.value === "link" ? canEdit("project") : canCreate("project")));

const open = ref(false);
const saving = ref(false);
const notice = ref("");
const form = ref({});
function openWindow() {
	form.value = {
		name: plan.value.title || "",
		code: "",
		category: plan.value.project_category || "",
		startDate: "",
		endDate: "",
		pm: "",
		withTerms: true,
		billingMethod: "",
		withEstimate: !!estimate.value,
		work: "tasks",
		groupIds: groups.value.map((g) => g.name),
		withQuantities: true,
	};
	notice.value = "";
	open.value = true;
}
const setsUpWork = computed(
	() => mode.value === "create" && form.value.withEstimate && !!estimate.value?.approved,
);
const adds = computed(() =>
	setsUpWork.value ? workToAddLabel(workToAdd(groups.value, form.value)) : "",
);

async function confirm() {
	const f = form.value;
	notice.value = "";
	if (mode.value === "create") {
		if (!f.name.trim()) return (notice.value = __("Give the project a name."));
		if (f.startDate && f.endDate && f.endDate < f.startDate)
			return (notice.value = __("The end date is before the start date."));
		if (setsUpWork.value && f.work !== "none" && !f.groupIds.length)
			return (notice.value = __("Tick at least one group, or choose Nothing for now."));
	}
	saving.value = true;
	try {
		if (mode.value === "link") {
			await linkOfferToProject(props.doctype, props.name, f.withTerms);
			open.value = false;
			showToast(__("Linked to {0}.", [plan.value.project_name]), "success");
			emit("done");
			return;
		}
		const res = await createProjectFromOffer(props.doctype, props.name, {
			project_name: f.name.trim(),
			code: f.code.trim(),
			project_category: f.category,
			start_date: f.startDate,
			end_date: f.endDate,
			pm: f.pm,
			with_payment_terms: f.withTerms ? 1 : 0,
			billing_method: f.billingMethod,
			with_estimate: f.withEstimate ? 1 : 0,
			work: setsUpWork.value ? f.work : "none",
			group_ids: setsUpWork.value && f.work !== "none" ? f.groupIds : null,
			with_quantities: f.withQuantities ? 1 : 0,
		});
		open.value = false;
		showToast(__("Project created"), "success");
		router.push(`/projects/${encodeURIComponent(res.project)}`);
	} catch (err) {
		notice.value = err.message;
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<div
		v-if="mode === 'create' || mode === 'link'"
		class="bg-info-50 border border-info-200 px-3 py-2.5 mb-3 flex flex-wrap items-center justify-between gap-3 rounded-md"
		data-test="offer-project"
	>
		<div class="text-xs text-ink-900 leading-relaxed flex-1 min-w-[14rem]">
			<template v-if="mode === 'link'">
				{{ __("Won. A project was already created from its estimate:") }}
				<DeskLink :to="`/projects/${plan.project}`">{{ plan.project_name }}</DeskLink
				>.
				{{ __("Link it to that project, so the agreed price goes there.") }}
			</template>
			<template v-else-if="estimate">
				{{ __("Won. Create the project. You can bring in its estimate") }}
				<DeskLink :to="`/boq/${estimate.name}`">{{ estimate.name }}</DeskLink
				>.
				{{
					estimate.approved
						? __("Its groups become work packages and its lines tasks.")
						: __("It is not approved yet: its work can be set up once it is.")
				}}
			</template>
			<template v-else>{{ __("Won. Create the project.") }}</template>
		</div>
		<button
			v-if="mayAct"
			type="button"
			class="desk-save-btn text-xs shrink-0"
			data-test="offer-project-open"
			@click="openWindow"
		>
			{{ mode === "link" ? __("Link to project") : __("Create project") }}
		</button>
	</div>

	<Teleport to="body">
		<div
			v-if="open"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-4"
			@click.self="open = false"
		>
			<div
				class="bg-white border border-ink-200 w-full max-w-2xl shadow-fp-lg flex flex-col"
				style="border-radius: 12px; max-height: calc(100dvh - 2rem)"
				role="dialog"
				aria-modal="true"
			>
				<header
					class="px-5 py-3 border-b border-ink-200 flex items-center justify-between"
				>
					<h2 class="text-sm font-semibold text-ink-900">
						{{
							mode === "link"
								? __("Link to {0}", [plan.project_name])
								: isTender
									? __("Create project from this tender")
									: __("Create project from this quotation")
						}}
					</h2>
					<button
						type="button"
						class="text-ink-500 hover:text-ink-900 text-lg leading-none"
						:aria-label="__('Close')"
						@click="open = false"
					>
						×
					</button>
				</header>
				<div class="p-5 space-y-5 overflow-y-auto flex-1 min-h-0">
					<div
						class="bg-ink-50 border border-ink-200 px-3 py-2.5 text-xs text-ink-700 leading-relaxed rounded-md"
					>
						{{ __("The contract value is the agreed price before tax:") }}
						<span class="font-semibold text-ink-900 tabular-nums">{{
							fmtINR(plan.price)
						}}</span>
					</div>
					<ProjectFields v-if="mode === 'create'" v-model="form" />
					<PaymentTermsChoice v-model="form.withTerms" :milestones="plan.milestones" />
					<BillingMethodChoice
						v-if="mode === 'create'"
						v-model="form.billingMethod"
						:milestones="plan.milestones"
						:transferred="form.withTerms"
					/>
					<template v-if="mode === 'create' && estimate">
						<ChoiceCards
							v-model="form.withEstimate"
							:label="__('Bring in the estimate {0}?', [estimate.name])"
							:options="[
								{
									key: true,
									label: __('Yes, bring it in'),
									sub: __(
										'It becomes the project\'s BOQ, and its planned cost the budget.',
									),
								},
								{
									key: false,
									label: __('Not now'),
									sub: __('Add it later from the estimate\'s page.'),
								},
							]"
						/>
						<WorkFromEstimate v-if="setsUpWork" v-model="form" :groups="groups" />
						<p v-else-if="form.withEstimate" class="text-xs text-ink-600">
							{{
								__(
									"The estimate is not approved yet. It joins the project now; set up its work from its page once it is approved.",
								)
							}}
						</p>
					</template>
				</div>
				<footer
					class="px-5 py-3 border-t border-ink-200 flex items-center justify-between gap-3"
				>
					<span class="text-xs" :class="notice ? 'text-danger-700' : 'text-ink-500'">{{
						notice || adds
					}}</span>
					<span class="flex items-center gap-2 shrink-0">
						<button
							type="button"
							class="text-xs px-3 py-1.5 border border-ink-200 rounded-md bg-white hover:bg-ink-50 text-ink-700"
							@click="open = false"
						>
							{{ __("Cancel") }}
						</button>
						<button
							type="button"
							class="desk-save-btn"
							data-test="offer-project-confirm"
							:disabled="saving"
							@click="confirm"
						>
							{{
								saving
									? __("Working…")
									: mode === "link"
										? __("Link")
										: __("Create project")
							}}
						</button>
					</span>
				</footer>
			</div>
		</div>
	</Teleport>
</template>

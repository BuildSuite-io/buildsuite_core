<script setup>
// The project side of an approved estimate. mode:
//   "create"  a new project from it (groups become work packages, items tasks)
//   "join"    the bid won for it already made the project: the estimate is added to that one
//   "setup"   it has its project: set up the work that is still missing
import { computed, ref } from "vue";
import { useRouter } from "vue-router";
import DeskLink from "@/components/desk/DeskLink.vue";
import BillingMethodChoice from "@/components/project-setup/BillingMethodChoice.vue";
import PaymentTermsChoice from "@/components/project-setup/PaymentTermsChoice.vue";
import ProjectFields from "@/components/project-setup/ProjectFields.vue";
import WorkFromEstimate from "@/components/project-setup/WorkFromEstimate.vue";
import * as boqApi from "@/utils/boqApi";
import { showToast } from "@/utils/appToast";
import { parseFrappeError } from "@/utils/frappeError";
import { fmtINR } from "@/utils/format";
import { workToAdd, workToAddLabel } from "@/utils/projectSetup";
import { __ } from "@/utils/translate";

const props = defineProps({
	mode: { type: String, required: true },
	boq: { type: Object, required: true },
	// { won, undecided, made, price } (api.boq.boq_project_options)
	options: { type: Object, default: () => ({}) },
});
// reload: set-up finished on the attached project; the page reloads the BOQ.
const emit = defineEmits(["close", "reload"]);
const router = useRouter();

const won = computed(() => (props.mode === "create" ? props.options.won : null));
const undecided = computed(() =>
	props.mode === "create" && !won.value ? props.options.undecided || [] : [],
);
const made = computed(() => (props.mode === "join" ? props.options.made : null));

const groups = ref([]);
const form = ref({
	name: props.boq.title || "",
	code: "",
	category: "",
	startDate: "",
	endDate: "",
	pm: "",
	withTerms: true,
	billingMethod: "",
	work: "tasks",
	groupIds: [],
	withQuantities: true,
});
const notice = ref("");
const busy = ref(false);
const adds = computed(() => workToAddLabel(workToAdd(groups.value, form.value)));

async function loadWorkPlan() {
	try {
		groups.value = (await boqApi.boqWorkPlan(props.boq.id)).groups;
		form.value.groupIds = groups.value.map((g) => g.name); // everything ticked to start with
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Could not load the BOQ groups"), "error");
	}
}
loadWorkPlan();

const offerPath = (o) =>
	`/${o.doctype === "Quotation" ? "quotations" : "tenders"}/${encodeURIComponent(o.name)}`;

async function confirmProject() {
	if (busy.value) return;
	const f = form.value;
	notice.value = "";
	if (props.mode === "create" && !f.name.trim())
		return (notice.value = __("Give the project a name."));
	if (f.startDate && f.endDate && f.endDate < f.startDate)
		return (notice.value = __("The end date is before the start date."));
	if (f.work !== "none" && !f.groupIds.length)
		return (notice.value = __("Tick at least one group, or choose Nothing for now."));
	busy.value = true;
	const work = { work: f.work, groupIds: f.groupIds, withQuantities: f.withQuantities };
	try {
		if (props.mode === "create") {
			const res = await boqApi.createProjectFromBoq(props.boq.id, {
				...work,
				name: f.name.trim(),
				code: f.code.trim() || null,
				projectCategory: f.category || null,
				startDate: f.startDate || null,
				endDate: f.endDate || null,
				pm: f.pm || null,
				withPaymentTerms: f.withTerms,
				billingMethod: f.billingMethod,
			});
			emit("close");
			showToast(
				__("Project created — {0} work package(s), {1} task(s).", [
					res.work.work_packages,
					res.work.tasks,
				]),
			);
			router.push(`/projects/${encodeURIComponent(res.project)}`);
			return;
		}
		if (props.mode === "join")
			await boqApi.attachEstimateToProject(props.boq.id, made.value.project);
		const res =
			f.work === "none"
				? { work_packages: 0, tasks: 0 }
				: await boqApi.setUpWorkFromBoq(props.boq.id, work);
		emit("close");
		showToast(
			__("Set up {0} work package(s) and {1} task(s).", [res.work_packages, res.tasks]),
		);
		emit("reload");
	} catch (err) {
		notice.value = parseFrappeError(err).summary ?? __("Could not create the project");
	} finally {
		busy.value = false;
	}
}
const TITLES = {
	create: __("Create a project from this estimate"),
	join: __("Add this estimate to its project"),
	setup: __("Set up work packages and tasks"),
};
</script>

<template>
	<div
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-4 sm:p-6"
		@click.self="emit('close')"
	>
		<div
			class="bg-white border border-ink-200 w-full max-w-2xl shadow-fp-lg flex flex-col"
			style="border-radius: 12px; max-height: calc(100dvh - 2rem)"
			role="dialog"
			:aria-label="TITLES[mode]"
			@click.stop
		>
			<header
				class="px-5 py-3 border-b border-ink-200 flex items-center justify-between"
				style="border-radius: 12px 12px 0 0"
			>
				<h2 class="text-sm font-semibold text-ink-900">{{ TITLES[mode] }}</h2>
				<button
					type="button"
					class="text-ink-500 hover:text-ink-900 text-lg leading-none flex-shrink-0 ms-3"
					:aria-label="__('Close')"
					@click="emit('close')"
				>
					×
				</button>
			</header>
			<div class="p-5 overflow-y-auto flex-1 space-y-5">
				<!-- A bid with no answer yet: its price is not the project's until it is won. -->
				<div
					v-if="undecided.length"
					class="bg-warning-50 border border-warning-200 px-3 py-2.5 text-xs text-ink-800 leading-relaxed rounded-md"
					data-test="undecided-bids"
				>
					<template v-for="(o, i) in undecided" :key="o.name"
						><template v-if="i">, </template
						><DeskLink :to="offerPath(o)">{{
							o.kind === "Tender"
								? __("Tender {0}", [o.name])
								: __("Quotation {0}", [o.name])
						}}</DeskLink></template
					>:
					{{
						__(
							"the client has not decided yet. The project takes this estimate's own price until it is won and linked. If the client already agreed, mark it won first.",
						)
					}}
				</div>
				<div
					v-if="mode === 'create'"
					class="bg-ink-50 border border-ink-200 px-3 py-2.5 text-xs text-ink-700 leading-relaxed rounded-md"
				>
					{{ __("Contract value:") }}
					<span class="font-semibold text-ink-900 tabular-nums">{{
						fmtINR(won ? won.taxable : options.price)
					}}</span
					>,
					<template v-if="won">
						{{ __("the price before tax of") }}
						<DeskLink :to="offerPath(won)">{{ won.name }}</DeskLink>
					</template>
					<template v-else>{{
						__("this estimate's planned cost plus its margin")
					}}</template>
				</div>
				<p v-if="made" class="text-xs text-ink-700 leading-relaxed">
					{{ __("{0} already made this project:", [made.name]) }}
					<DeskLink :to="`/projects/${made.project}`">{{ made.project_name }}</DeskLink
					>.
					{{ __("The estimate and its revisions become its BOQ.") }}
				</p>
				<ProjectFields v-if="mode === 'create'" v-model="form" />
				<PaymentTermsChoice
					v-if="won"
					v-model="form.withTerms"
					:milestones="won.milestones"
				/>
				<BillingMethodChoice
					v-if="mode === 'create'"
					v-model="form.billingMethod"
					:milestones="won?.milestones"
					:transferred="form.withTerms"
				/>
				<WorkFromEstimate v-model="form" :groups="groups" :setup="mode === 'setup'" />
			</div>
			<footer
				class="px-5 py-3 border-t border-ink-200 flex items-center justify-between gap-3"
				style="border-radius: 0 0 12px 12px"
			>
				<span class="text-xs" :class="notice ? 'text-danger-700' : 'text-ink-500'">{{
					notice || adds
				}}</span>
				<span class="flex items-center gap-2 shrink-0">
					<button
						type="button"
						class="text-xs px-3 py-1.5 border border-ink-200 rounded-md bg-white hover:bg-ink-50 text-ink-700"
						@click="emit('close')"
					>
						{{ __("Cancel") }}
					</button>
					<button
						type="button"
						class="desk-save-btn"
						data-test="boq-project-confirm"
						:disabled="busy"
						@click="confirmProject"
					>
						{{
							busy
								? __("Working…")
								: mode === "create"
									? __("Create project")
									: mode === "join"
										? __("Add to project")
										: __("Set up work")
						}}
					</button>
				</span>
			</footer>
		</div>
	</div>
</template>

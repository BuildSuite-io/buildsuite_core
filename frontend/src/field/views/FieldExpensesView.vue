<script setup>
// /money/expenses (prototype SiteExpensesView, S231/S493). The screen opens on my expenses; ?new=1
// is the form: amount + what it was for + project + receipt photo. Paid from my petty cash float,
// with me as the holder (read-only context). The project defaults to my first project but stays
// editable: universal in the UI, project-tagged in the data.
//
// Saved through the full app's endpoint (api.expense_entry.save_expense) as a draft awaiting
// verification; the receipt photos are then attached to the Expense Entry as files, which the
// full app's expense detail shows. The live Expense Entry needs an expense account on its line,
// which the prototype has no field for, so the form asks for one.
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import FieldForm from "../components/FieldForm.vue";
import FieldPhotoStrip from "../components/FieldPhotoStrip.vue";
import FieldRecordList from "../components/FieldRecordList.vue";
import { uploadSitePhotos } from "../photos";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import { listExpenseAccounts, saveExpense } from "@/data/expenseEntryApi";
import { getFieldExpenses } from "@/data/fieldMoneyApi";
import { showToast } from "@/utils/appToast";
import { currencySymbol, fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const route = useRoute();
const router = useRouter();
const creating = computed(() => route.query.new === "1");

const data = ref(null);
const loading = ref(true);
async function load() {
	loading.value = true;
	try {
		data.value = await getFieldExpenses();
	} catch (err) {
		showToast(err.message, "error");
	} finally {
		loading.value = false;
	}
}
onMounted(load);

const NO_EMPLOYEE = __(
	"Your user account isn't linked to an Employee, so spend can't be logged. Ask an administrator to set the Employee's User ID."
);
const canLog = computed(() => !!data.value?.can_log);
const blockNote = computed(() => (data.value && !canLog.value ? NO_EMPLOYEE : ""));
const symbol = computed(() => currencySymbol(data.value?.currency || undefined));

const projects = computed(() => data.value?.projects || []);
const projectOptions = computed(() =>
	projects.value.map((p) => ({
		value: p.name,
		label: p.project_name || p.name,
		hint: p.customer || "",
	}))
);
const defaultProject = computed(
	() => projects.value.find((p) => p.name === data.value?.default_project) || null
);

const amount = ref(null);
const description = ref("");
const projectId = ref("");
const expenseAccount = ref("");
const photos = ref([]);
const saving = ref(false);

// Default project from context (my first project) but editable.
const effectiveProject = computed(() => projectId.value || defaultProject.value?.name || "");

// The expense accounts of the project's company (an account must belong to it).
const company = computed(
	() => projects.value.find((p) => p.name === effectiveProject.value)?.company || ""
);
const accounts = ref([]);
watch(
	company,
	async (c) => {
		accounts.value = [];
		if (!c) return;
		try {
			accounts.value = (await listExpenseAccounts(c)).map((a) => a.name);
		} catch (err) {
			showToast(err.message, "error");
		}
		if (!accounts.value.includes(expenseAccount.value)) {
			expenseAccount.value = accounts.value.length === 1 ? accounts.value[0] : "";
		}
	},
	{ immediate: true }
);

const canSubmit = computed(
	() =>
		canLog.value &&
		Number(amount.value) > 0 &&
		description.value.trim() &&
		effectiveProject.value &&
		expenseAccount.value
);

async function submit() {
	if (!canSubmit.value) return;
	saving.value = true;
	let saved;
	try {
		saved = await saveExpense({
			project: effectiveProject.value,
			paid_from: "petty",
			rows: [
				{
					expense_account: expenseAccount.value,
					amount: Number(amount.value),
					description: description.value.trim(),
				},
			],
		});
	} catch (err) {
		showToast(err.message, "error");
		saving.value = false;
		return;
	}
	try {
		await uploadSitePhotos(photos.value, "Expense Entry", saved.name);
	} catch {
		showToast(__("Expense saved, but the receipt photo could not be uploaded."), "error");
	}
	await load();
	const row = data.value?.expenses?.find((e) => e.name === saved.name);
	showToast(__("Expense logged — {0}", [row?.amount || amount.value]));
	amount.value = null;
	description.value = "";
	photos.value = [];
	saving.value = false;
	router.replace({ path: route.path }); // back to my expenses, the new one on top
}

const STATUS_PILL = {
	Draft: "bg-ink-100 text-ink-700",
	Submitted: "bg-success-50 text-success-700",
	Cancelled: "bg-danger-50 text-danger-700",
};

const pastRows = computed(() =>
	(data.value?.expenses || []).map((e) => ({
		key: e.name,
		headline: e.amount,
		subs: [e.description, [fmtDate(e.date), e.project_name].filter(Boolean).join(" · ")],
		pill: e.status === "Submitted" ? __("Verified") : __(e.status),
		pillClass: STATUS_PILL[e.status] || "bg-ink-100 text-ink-700",
	}))
);
</script>

<template>
	<FieldRecordList
		v-if="!creating"
		:title="__('My expenses')"
		:rows="pastRows"
		:loading="loading"
		:new-label="__('+ New expense')"
		:can-create="canLog"
		:block-note="blockNote"
		:empty-title="__('No expenses from you yet')"
		:empty-text="__('Site spend you log from your petty cash is listed here.')"
	/>
	<FieldForm
		v-else
		:context="[
			{ label: __('Paid from'), value: __('My petty cash float') },
			{ label: __('Holder'), value: data?.holder || '' },
		]"
		:primary-label="__('Submit expense')"
		:disabled="!canSubmit"
		:busy="saving"
		:block-note="blockNote"
		@submit="submit"
	>
		<div>
			<label for="field-exp-amount" class="block text-sm font-medium text-ink-700 mb-2">{{
				__("Amount ({0})", [symbol])
			}}</label>
			<input
				id="field-exp-amount"
				v-model.number="amount"
				type="number"
				inputmode="decimal"
				min="0"
				placeholder="0"
				class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl tabular-nums focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
				data-field-exp-amount
			/>
		</div>
		<div>
			<label for="field-exp-desc" class="block text-sm font-medium text-ink-700 mb-2">{{
				__("What was it for?")
			}}</label>
			<textarea
				id="field-exp-desc"
				v-model="description"
				rows="2"
				:placeholder="__('e.g. Diesel for the mixer')"
				class="w-full px-4 py-3 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
				data-field-exp-desc
			></textarea>
		</div>
		<div>
			<p class="block text-sm font-medium text-ink-700 mb-2">{{ __("Project") }}</p>
			<div class="field-select">
				<DeskSearchableSelect
					v-model="projectId"
					:options="projectOptions"
					:placeholder="
						defaultProject
							? __('{0} (default)', [
									defaultProject.project_name || defaultProject.name,
							  ])
							: __('— none —')
					"
					:search-placeholder="__('Search projects…')"
					allow-clear
				/>
			</div>
		</div>
		<div>
			<label for="field-exp-account" class="block text-sm font-medium text-ink-700 mb-2">{{
				__("Expense account")
			}}</label>
			<select
				id="field-exp-account"
				v-model="expenseAccount"
				class="w-full h-12 px-4 text-base bg-white border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
				data-field-exp-account
			>
				<option value="" disabled>{{ __("Pick an account…") }}</option>
				<option v-for="a in accounts" :key="a" :value="a">{{ a }}</option>
			</select>
		</div>
		<div>
			<p class="block text-sm font-medium text-ink-700 mb-2">{{ __("Receipt photo") }}</p>
			<FieldPhotoStrip v-model="photos" :label="__('Capture receipt')" />
		</div>
	</FieldForm>
</template>

<style scoped>
.field-select :deep(.desk-input) {
	min-height: 48px;
	font-size: 16px;
	border-radius: 12px;
}
</style>

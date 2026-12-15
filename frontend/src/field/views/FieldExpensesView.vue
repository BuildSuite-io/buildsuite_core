<script setup>
// /money/expenses (prototype SiteExpensesView, S231/S493). Paid from my petty cash float, with me as
// the holder (read-only context).
//
//   /money/expenses               my expenses: search and status chips, applied on the server
//   /money/expenses?new=1         the form: amount + what it was for + project + account + receipt
//   /money/expenses/<name>        one expense, read-only, with the action bar (FieldRecordActions)
//   /money/expenses/<name>?edit=1 the form again, pre-filled, while it is a draft
//
// Saving makes a DRAFT (api.expense_entry.save_expense). A draft expense IS the one awaiting
// verification: there is no further step for the holder. Finance verifies it (submits it, which
// posts the Journal Entry) from Review or the full app, or sends it back with a reason, which the
// record shows. So the action bar offers the holder Edit and Delete on a draft; someone in finance
// also gets Submit (verify) and, once verified, Cancel (api.field_records routes both through
// api.expense_entry's endpoints). Receipt photos are attached to the Expense Entry as files.
//
// The project defaults to mine when I see exactly one active project, and stays editable; the
// project picker searches the server. The live Expense Entry needs an expense account on its line,
// which the prototype has no field for, so the form asks for one.
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import FieldForm from "../components/FieldForm.vue";
import FieldMoneyRecord from "../components/FieldMoneyRecord.vue";
import FieldPhotoStrip from "../components/FieldPhotoStrip.vue";
import FieldLoadMore from "../components/FieldLoadMore.vue";
import FieldRecordActions from "../components/FieldRecordActions.vue";
import FieldRecordList from "../components/FieldRecordList.vue";
import { usePagedList } from "../usePagedList";
import { uploadSitePhotos } from "../photos";
import { listExpenseAccounts, saveExpense } from "@/data/expenseEntryApi";
import {
	getFieldExpense,
	getFieldExpenses,
	listFieldExpenses,
	searchFieldExpenseProjects,
} from "@/data/fieldMoneyApi";
import { showToast } from "@/utils/appToast";
import { currencySymbol, fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	recordId: { type: String, default: "" }, // /money/expenses/:recordId opens one expense
});
const route = useRoute();
const router = useRouter();
const LIST = "/money/expenses";
const creating = computed(() => !props.recordId && route.query.new === "1");
const editing = computed(() => !!props.recordId && route.query.edit === "1");
const viewing = computed(() => !!props.recordId && !editing.value);
const recordPath = (name) => `${LIST}/${encodeURIComponent(name)}`;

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
// My expenses, a page at a time; the status chip and the search go to the server.
const filters = computed(() => [
	{ value: "", label: __("All") },
	{ value: "Draft", label: __("Draft") },
	{ value: "Submitted", label: __("Verified") },
	{ value: "Cancelled", label: __("Cancelled") },
]);
const status = ref("");
const expenses = usePagedList((args) => listFieldExpenses({ ...args, status: status.value }));
watch(status, () => expenses.load());
watch(expenses.error, (msg) => msg && showToast(msg, "error"));
onMounted(load);
// The list loads when it is shown (and again on coming back to it from a record).
watch(
	() => props.recordId,
	(id) => !id && expenses.load(),
	{ immediate: true }
);

const NO_EMPLOYEE = __(
	"Your user account isn't linked to an Employee, so spend can't be logged. Ask an administrator to set the Employee's User ID."
);
const canLog = computed(() => !!data.value?.can_log);
const blockNote = computed(() => (data.value && !canLog.value ? NO_EMPLOYEE : ""));
const symbol = computed(() => currencySymbol(data.value?.currency || undefined));

const defaultProject = computed(() => data.value?.default_project || null);

const amount = ref(null);
const description = ref("");
const picked = ref(null); // { name, project_name, company } chosen in the picker
const expenseAccount = ref("");
const photos = ref([]);
const saving = ref(false);

// The project: the one picked, else the default (my only project).
const project = computed(() => picked.value || defaultProject.value);
const effectiveProject = computed(() => project.value?.name || "");

// The project picker: a search on the server, opened from the field.
const pickerOpen = ref(false);
const projectSearch = usePagedList((args) => searchFieldExpenseProjects(args));
function openPicker() {
	pickerOpen.value = true;
	if (!projectSearch.loaded.value) projectSearch.load();
}
function pick(p) {
	picked.value = p
		? { name: p.name, project_name: p.project_name || p.name, company: p.company }
		: null;
	pickerOpen.value = false;
}

// The expense accounts of the project's company (an account must belong to it).
const company = computed(() => project.value?.company || "");
const accounts = ref([]);
const accountsLoaded = ref(false);
watch(
	company,
	async (c) => {
		accounts.value = [];
		accountsLoaded.value = false;
		if (!c) return;
		try {
			accounts.value = (await listExpenseAccounts(c)).map((a) => a.name);
		} catch (err) {
			showToast(err.message, "error");
		}
		accountsLoaded.value = true;
		if (!accounts.value.includes(expenseAccount.value)) {
			expenseAccount.value = accounts.value.length === 1 ? accounts.value[0] : "";
		}
	},
	{ immediate: true }
);

const canSubmit = computed(
	() =>
		(editing.value || canLog.value) &&
		Number(amount.value) > 0 &&
		description.value.trim() &&
		effectiveProject.value &&
		expenseAccount.value
);

function resetForm() {
	amount.value = null;
	description.value = "";
	picked.value = null;
	photos.value = [];
	pickerOpen.value = false;
}

// The lines save_expense is given: the form edits the first; any others (an expense filed with
// several lines in the full app) are kept as they are.
function lines() {
	const first = {
		expense_account: expenseAccount.value,
		amount: Number(amount.value),
		description: description.value.trim(),
	};
	if (!editing.value || !record.value) return [first];
	const [orig, ...rest] = record.value.rows;
	const keep = (r) => ({
		expense_account: r.expense_account,
		amount: r.amount_value,
		description: r.description,
		cost_code: r.cost_code,
		attachment: r.attachment,
		project: r.project,
	});
	return [
		{ ...(orig ? keep(orig) : {}), ...first, project: effectiveProject.value },
		...rest.map(keep),
	];
}

async function submit() {
	if (!canSubmit.value) return;
	saving.value = true;
	const rec = editing.value ? record.value : null;
	let saved;
	try {
		saved = await saveExpense({
			project: effectiveProject.value,
			// save_expense sets every field it is given: an edit keeps how it was paid, its date
			// and its holder.
			...(rec
				? {
						name: rec.name,
						date: rec.date,
						employee: rec.employee,
						paid_from: rec.paid_from === "Company" ? "company" : "petty",
						company_account: rec.payment_account,
				  }
				: { paid_from: "petty" }),
			rows: lines(),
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
	showToast(rec ? __("{0} saved", [saved.name]) : __("{0} saved as a draft", [saved.name]));
	resetForm();
	saving.value = false;
	router.replace(recordPath(saved.name));
}

// ---- one expense (view, edit) -------------------------------------------------------------
const record = ref(null);
const recordLoading = ref(false);
async function loadRecord() {
	if (!props.recordId) return;
	recordLoading.value = true;
	try {
		record.value = await getFieldExpense(props.recordId);
	} catch (err) {
		record.value = null;
		showToast(err.message, "error");
	} finally {
		recordLoading.value = false;
	}
}

// Open the right screen for the route: the record for view / edit, a clean form for new.
watch(
	() => [props.recordId, editing.value, creating.value],
	async ([id, edit, isNew]) => {
		if (isNew) {
			resetForm();
			return;
		}
		if (!id) return;
		await loadRecord();
		const r = record.value;
		if (!edit || !r || r.name !== props.recordId) return;
		// Only a draft opens in edit; a verified or cancelled expense shows read-only.
		if (r.docstatus !== 0) {
			router.replace(recordPath(id));
			return;
		}
		const first = r.rows[0] || {};
		amount.value = first.amount_value ?? null;
		description.value = first.description || "";
		picked.value = r.project
			? { name: r.project, project_name: r.project_name || r.project, company: r.company }
			: null;
		expenseAccount.value = first.expense_account || "";
		photos.value = [];
	},
	{ immediate: true }
);

const recordFacts = computed(() => {
	const r = record.value;
	if (!r) return [];
	const accounts = [...new Set(r.rows.map((x) => x.expense_account).filter(Boolean))];
	const costCodes = [...new Set(r.rows.map((x) => x.cost_code?.label).filter(Boolean))];
	return [
		[__("Project"), r.project_name || ""],
		[__("Date"), r.date ? fmtDate(r.date) : ""],
		[__("Expense account"), accounts.join(", ")],
		[__("Cost code"), costCodes.join(", ")],
		[
			__("Paid from"),
			r.paid_from === "Company" ? __("A company account") : __("My petty cash float"),
		],
		[__("Holder"), r.employee_name || ""],
		[__("Raised by"), r.raised_for_me ? r.raised_by_name : ""],
	];
});
// The lines, when it has more than one (one line is the header's description and amount).
const recordLines = computed(() => (record.value?.rows?.length > 1 ? record.value.rows : []));
const recordState = computed(() => {
	const r = record.value;
	if (!r) return { pill: "", cls: "", note: "" };
	if (r.docstatus === 1)
		return {
			pill: __("Verified"),
			cls: STATUS_PILL.Submitted,
			note: __("Verified by finance."),
		};
	if (r.docstatus === 2) return { pill: __("Cancelled"), cls: STATUS_PILL.Cancelled, note: "" };
	if (r.sent_back)
		return {
			pill: __("Sent back"),
			cls: STATUS_PILL.SentBack,
			note: __("Change it as asked: finance sees it again once you save."),
		};
	return {
		pill: __("Draft"),
		cls: STATUS_PILL.Draft,
		note: __("Awaiting verification by finance."),
	};
});
// The description the person typed: the first line's (the header's is built from the lines).
const recordDescription = computed(() =>
	record.value && !recordLines.value.length
		? record.value.rows[0]?.description || record.value.description || ""
		: record.value?.description || ""
);

function onDeleted() {
	router.replace(LIST);
}

const STATUS_PILL = {
	Draft: "bg-ink-100 text-ink-700",
	SentBack: "bg-danger-50 text-danger-700",
	Submitted: "bg-success-50 text-success-700",
	Cancelled: "bg-danger-50 text-danger-700",
};

const pastRows = computed(() =>
	expenses.rows.value.map((e) => ({
		key: e.name,
		headline: e.amount,
		subs: [e.description, [fmtDate(e.date), e.project_name].filter(Boolean).join(" · ")],
		pill:
			e.status === "Submitted"
				? __("Verified")
				: e.sent_back
				? __("Sent back")
				: __(e.status),
		pillClass: STATUS_PILL[e.sent_back ? "SentBack" : e.status] || "bg-ink-100 text-ink-700",
		to: recordPath(e.name),
	}))
);
</script>

<template>
	<template v-if="viewing">
		<FieldMoneyRecord
			:loading="recordLoading"
			:found="!!record"
			:name="record?.name || recordId"
			:amount="record?.total || ''"
			:pill="recordState.pill"
			:pill-class="recordState.cls"
			:note="recordState.note"
			:description="recordDescription"
			:sent-back="record?.sent_back || null"
			:facts="recordFacts"
			:attachments="record?.attachments || []"
			:attachments-label="__('Receipts')"
			@removed="loadRecord"
		>
			<template v-if="recordLines.length">
				<p class="text-sm font-medium text-ink-700 mt-5 mb-2">{{ __("Lines") }}</p>
				<div class="border border-ink-200 rounded-2xl overflow-hidden">
					<div
						v-for="(l, i) in recordLines"
						:key="i"
						class="px-4 py-3 border-b border-ink-100 last:border-0"
					>
						<div class="flex items-baseline gap-2">
							<p class="flex-1 min-w-0 text-base text-ink-900 break-words">
								{{ l.description || l.expense_account }}
							</p>
							<p
								class="text-base font-semibold text-ink-900 tabular-nums whitespace-nowrap"
							>
								{{ l.amount }}
							</p>
						</div>
						<p class="text-xs text-ink-500 mt-0.5">
							{{
								[l.expense_account, l.cost_code?.label].filter(Boolean).join(" · ")
							}}
						</p>
					</div>
				</div>
			</template>
		</FieldMoneyRecord>
		<FieldRecordActions
			v-if="record"
			doctype="Expense Entry"
			:name="record.name"
			:noun="__('expense')"
			@edit="router.push({ path: recordPath(record.name), query: { edit: '1' } })"
			@changed="loadRecord"
			@deleted="onDeleted"
		/>
	</template>
	<FieldRecordList
		v-else-if="!creating && !editing"
		v-model:search="expenses.search.value"
		v-model:filter="status"
		searchable
		:search-placeholder="__('Search description, project or ID')"
		:filters="filters"
		:title="__('My expenses')"
		:rows="pastRows"
		:loading="loading || expenses.loading.value"
		:total="expenses.total.value"
		:has-more="expenses.hasMore.value"
		:loading-more="expenses.loadingMore.value"
		:new-label="__('+ New expense')"
		:can-create="canLog"
		:block-note="blockNote"
		:empty-title="__('No expenses from you yet')"
		:empty-text="__('Site spend you log from your petty cash is listed here.')"
		@more="expenses.loadMore()"
	/>
	<FieldForm
		v-else
		:context="
			editing && record
				? [
						{ label: __('Expense'), value: record.name },
						{
							label: __('Paid from'),
							value:
								record.paid_from === 'Company'
									? __('A company account')
									: __('My petty cash float'),
						},
						{ label: __('Holder'), value: record.employee_name || '' },
				  ]
				: [
						{ label: __('Paid from'), value: __('My petty cash float') },
						{ label: __('Holder'), value: data?.holder || '' },
				  ]
		"
		:primary-label="editing ? __('Save changes') : __('Save expense')"
		:disabled="!canSubmit"
		:busy="saving"
		:block-note="editing ? '' : blockNote"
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
			<button
				v-if="!pickerOpen"
				type="button"
				class="w-full h-12 px-4 text-start text-base bg-white border border-ink-200 rounded-xl flex items-center gap-2 active:bg-ink-50"
				data-field-exp-project
				@click="openPicker"
			>
				<span
					class="flex-1 min-w-0 truncate"
					:class="project ? 'text-ink-900' : 'text-ink-400'"
				>
					{{
						picked
							? picked.project_name
							: defaultProject
							? __("{0} (default)", [defaultProject.project_name])
							: __("— none —")
					}}
				</span>
				<span class="text-ink-400" aria-hidden="true">▾</span>
			</button>
			<div v-else class="border border-ink-200 rounded-xl p-2" data-field-exp-project-picker>
				<input
					v-model="projectSearch.search.value"
					type="search"
					autocomplete="off"
					:placeholder="__('Search projects…')"
					class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
				/>
				<p
					v-if="projectSearch.loading.value && !projectSearch.rows.value.length"
					class="px-2 py-3 text-sm text-ink-500"
				>
					{{ __("Loading…") }}
				</p>
				<p
					v-else-if="!projectSearch.rows.value.length"
					class="px-2 py-3 text-sm text-ink-500"
				>
					{{
						projectSearch.search.value.trim()
							? __("No project matches “{0}”.", [projectSearch.search.value.trim()])
							: __("No projects assigned")
					}}
				</p>
				<div class="mt-1 max-h-72 overflow-y-auto">
					<button
						v-for="p in projectSearch.rows.value"
						:key="p.name"
						type="button"
						class="w-full text-start px-3 py-2 min-h-[48px] rounded-lg active:bg-brand-50"
						:class="p.name === effectiveProject ? 'bg-brand-50' : ''"
						@click="pick(p)"
					>
						<span class="block text-base text-ink-900">{{
							p.project_name || p.name
						}}</span>
						<span v-if="p.customer" class="block text-xs text-ink-500">{{
							p.customer
						}}</span>
					</button>
				</div>
				<FieldLoadMore
					:shown="projectSearch.rows.value.length"
					:total="projectSearch.total.value"
					:has-more="projectSearch.hasMore.value"
					:loading="projectSearch.loadingMore.value"
					@more="projectSearch.loadMore()"
				/>
				<div class="flex gap-2 mt-2">
					<button
						v-if="picked"
						type="button"
						class="flex-1 h-11 rounded-xl border border-ink-200 text-sm text-ink-700 active:bg-ink-50"
						@click="pick(null)"
					>
						{{ __("Clear") }}
					</button>
					<button
						type="button"
						class="flex-1 h-11 rounded-xl border border-ink-200 text-sm text-ink-700 active:bg-ink-50"
						@click="pickerOpen = false"
					>
						{{ __("Cancel") }}
					</button>
				</div>
			</div>
		</div>
		<div>
			<label for="field-exp-account" class="block text-sm font-medium text-ink-700 mb-2">{{
				__("Expense account")
			}}</label>
			<!-- An account belongs to the project's company: the project comes first. -->
			<p
				v-if="!company"
				class="h-12 px-4 flex items-center text-sm text-ink-500 bg-ink-50 border border-ink-200 rounded-xl"
				data-field-exp-account-needs-project
			>
				{{ __("Pick a project to see its expense accounts") }}
			</p>
			<template v-else>
				<select
					id="field-exp-account"
					v-model="expenseAccount"
					class="w-full h-12 px-4 text-base bg-white border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
					data-field-exp-account
				>
					<option value="" disabled>{{ __("Pick an account…") }}</option>
					<option v-for="a in accounts" :key="a" :value="a">{{ a }}</option>
				</select>
				<p v-if="accountsLoaded && !accounts.length" class="mt-1 text-sm text-ink-500">
					{{ __("This project's company has no expense account you may use.") }}
				</p>
			</template>
		</div>
		<div>
			<p class="block text-sm font-medium text-ink-700 mb-2">{{ __("Receipt photo") }}</p>
			<p v-if="editing && record?.attachments?.length" class="text-sm text-ink-600 mb-2">
				{{
					record.attachments.length === 1
						? __("1 receipt already attached; a new photo is added to it.")
						: __("{0} receipts already attached; a new photo is added to them.", [
								record.attachments.length,
						  ])
				}}
			</p>
			<FieldPhotoStrip
				v-model="photos"
				:label="__('Capture receipt')"
				:saved="editing ? record?.attachments || [] : []"
				@removed="loadRecord"
			/>
		</div>
	</FieldForm>
</template>

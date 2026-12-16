<script setup>
// Project Finance › Expenses — a faithful port of the prototype panel, wired to
// the live Expense Entry doctype. ERPNext docstatus lifecycle: Draft → Submitted →
// Cancelled. Submit = accountant verification; only Submitted expenses hit balances
// & reports. Tabs: To Submit / All Expenses / My Expenses.
import { computed, reactive, ref, watch } from "vue";
import { useRoute } from "vue-router";
import FileUploadHandler from "frappe-ui-file-upload-handler";
import { useConfirm } from "@/composables/useConfirm";
import { showToast } from "@/utils/appToast";
import {
	expenseContext,
	listExpenses,
	getExpense,
	saveExpense,
	submitExpense,
	cancelExpense,
	listExpensePayAccounts,
} from "@/data/expenseEntryApi";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import CostCodePicker from "@/components/CostCodePicker.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import UserAvatar from "@/components/UserAvatar.vue";
import {
	activeCompanyFilter,
	workingCompanyFilter,
	useActiveCompany,
} from "@/composables/useActiveCompany";
import { usePermissions } from "@/composables/usePermissions";
import { usePagination } from "@/composables/usePagination";
import DeskPaginationFooter from "@/components/desk/DeskPaginationFooter.vue";
import DeskListCount from "@/components/desk/DeskListCount.vue";
import { fmtDate, fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const { canCreate, canEdit, canDelete, canReadAll } = usePermissions();

// Every account/project/employee picker is scoped to the active (default) company. This is
// the single-company seam — see useActiveCompany. Empty pre-boot → picker unfiltered, but
// the server-side company guard still blocks a cross-company save.
const companyFilter = activeCompanyFilter();
const activeCompany = useActiveCompany();
// Accounts must never cross companies, even when awareness is off (a site can hold more than
// one company's ledgers) — so scope Account pickers to the working company unconditionally.
const accountCompanyFilter = workingCompanyFilter();

const breadcrumbs = [
	{ label: __("Project Finance"), to: "/project-finance" },
	{ label: __("Expenses") },
];
const confirmDialog = useConfirm();

const ctx = ref({ employee: null, can_submit: false });
async function loadContext() {
	try {
		ctx.value = await expenseContext();
	} catch {
		/* ignore */
	}
}
loadContext();
const canLog = computed(() => !!ctx.value.employee);
const canVerify = computed(() => !!ctx.value.can_submit);

// --- data ---
const expenses = ref([]);
const loading = ref(true);
async function loadExpenses() {
	loading.value = true;
	try {
		expenses.value = await listExpenses();
	} catch (err) {
		showToast(err.message || __("Failed to load expenses"), "error");
	} finally {
		loading.value = false;
	}
}
loadExpenses();

function holderName(e) {
	return e.employee_name || e.employee || "—";
}
function projectName(e) {
	return e.project_name || e.project || "—";
}
function sourceChipClass(source) {
	return source === "Petty Cash" ? "bg-info-50 text-info-700" : "bg-ink-100 text-ink-600";
}

// --- tabs ---
const toSubmit = computed(() =>
	expenses.value
		.filter((e) => e.status === "Draft")
		.slice()
		.sort((a, b) => (a.date || "").localeCompare(b.date || ""))
);
const myExpensesAll = computed(() =>
	expenses.value.filter((e) => e.employee === ctx.value.employee)
);
const tabs = computed(() => {
	const t = [];
	// Approver queue — only a role that can submit (the finance approvers).
	if (canVerify.value)
		t.push({ id: "queue", label: __("To Submit"), count: toSubmit.value.length });
	// Org-wide view — only roles NOT limited by ownership (they read every entry).
	if (canReadAll("expense")) t.push({ id: "all", label: __("All Expenses") });
	t.push({ id: "mine", label: __("My Expenses") });
	return t;
});
// Deep-link: a dashboard row can open a specific tab via `?tab=<id>` (e.g. queue = To Submit).
const route = useRoute();
const tab = ref(typeof route.query.tab === "string" ? route.query.tab : null);
const activeTab = computed(() =>
	tab.value && tabs.value.some((t) => t.id === tab.value) ? tab.value : tabs.value[0]?.id
);

// --- filters (All / My) ---
const search = ref("");
const statusFilter = ref("");
const from = ref("");
const to = ref("");
const holderFilter = ref(""); // employee id — All Expenses only (My Expenses is already one holder)
const accountFilter = ref(""); // expense account
const hasFilters = computed(
	() =>
		search.value ||
		statusFilter.value ||
		holderFilter.value ||
		accountFilter.value ||
		from.value ||
		to.value
);
function clearFilters() {
	search.value = "";
	statusFilter.value = "";
	holderFilter.value = "";
	accountFilter.value = "";
	from.value = "";
	to.value = "";
}
// Pickers offer only holders / accounts that actually appear in the rows they filter.
const holderOptions = computed(() => {
	const seen = new Map();
	for (const e of expenses.value) if (e.employee) seen.set(e.employee, holderName(e));
	return [...seen]
		.map(([value, label]) => ({ value, label }))
		.sort((a, b) => a.label.localeCompare(b.label));
});
const accountsOf = (rows) =>
	[...new Set(rows.map((e) => e.expense_account).filter(Boolean))]
		.sort((a, b) => a.localeCompare(b))
		.map((a) => ({ value: a, label: a }));
const allAccountOptions = computed(() => accountsOf(expenses.value));
const myAccountOptions = computed(() => accountsOf(myExpensesAll.value));
function inPeriod(d) {
	return (!from.value || d >= from.value) && (!to.value || d <= to.value);
}

// ---- sorting (prototype S385) ----
// Default to the order expenses were ENTERED, not spent: a receipt logged days after its spend
// date lands mid-list under a date sort and reads as though it never saved. The name (EXP-…) runs
// in entry sequence, so it breaks ties the way a human expects.
const SORT_OPTIONS = [
	{ key: "created-desc", label: __("Entered — newest first") },
	{ key: "created-asc", label: __("Entered — oldest first") },
	{ key: "modified-desc", label: __("Last modified — newest first") },
	{ key: "modified-asc", label: __("Last modified — oldest first") },
	{ key: "date-desc", label: __("Expense date — newest first") },
	{ key: "date-asc", label: __("Expense date — oldest first") },
	{ key: "amount-desc", label: __("Amount — highest first") },
	{ key: "amount-asc", label: __("Amount — lowest first") },
	{ key: "status-submitted", label: __("Status — Submitted first") },
];
const sortBy = ref("created-desc");
const STATUS_RANK = { Submitted: 0, Draft: 1, Cancelled: 2 };
const cmpText = (x, y) => (x || "").localeCompare(y || "");
function applySort(arr) {
	const rows = arr.slice();
	switch (sortBy.value) {
		case "created-asc":
			return rows.sort((a, b) => cmpText(a.created, b.created) || cmpText(a.name, b.name));
		case "modified-desc": // the order Desk's list opens in
			return rows.sort(
				(a, b) =>
					cmpText(b.modified || b.created, a.modified || a.created) ||
					cmpText(b.name, a.name)
			);
		case "modified-asc":
			return rows.sort(
				(a, b) =>
					cmpText(a.modified || a.created, b.modified || b.created) ||
					cmpText(a.name, b.name)
			);
		case "date-desc":
			return rows.sort((a, b) => cmpText(b.date, a.date) || cmpText(b.name, a.name));
		case "date-asc":
			return rows.sort((a, b) => cmpText(a.date, b.date) || cmpText(a.name, b.name));
		case "amount-desc":
			return rows.sort(
				(a, b) => (b.amount || 0) - (a.amount || 0) || cmpText(b.name, a.name)
			);
		case "amount-asc":
			return rows.sort(
				(a, b) => (a.amount || 0) - (b.amount || 0) || cmpText(a.name, b.name)
			);
		case "status-submitted": // Submitted, then Draft, then Cancelled; last modified first within each
			// (the order Desk's list shows for the same status), so the two screens line up.
			return rows.sort(
				(a, b) =>
					(STATUS_RANK[a.status] ?? 9) - (STATUS_RANK[b.status] ?? 9) ||
					cmpText(b.modified || b.created, a.modified || a.created) ||
					cmpText(b.name, a.name)
			);
		default: // created-desc — Entered, newest first
			return rows.sort((a, b) => cmpText(b.created, a.created) || cmpText(b.name, a.name));
	}
}

// Amount search: typed as 1500, 1,500, 1500.50 or with the currency symbol, it matches the amount
// as stored and as shown in the list.
function amountMatches(e, term) {
	if (/[a-z]/i.test(term)) return false; // words are not amounts: "Block 2" must not match 2
	const digits = term.replace(/[^\d.]/g, "");
	if (!digits) return false;
	const n = Number(e.amount) || 0;
	const shown = fmtINR(e.amount).replace(/[^\d.]/g, "");
	return [String(n), n.toFixed(2), shown].some((s) => s.includes(digits));
}

const allExpenses = computed(() => {
	const term = search.value.trim().toLowerCase();
	const rows = expenses.value.filter(
		(e) =>
			(!statusFilter.value || e.status === statusFilter.value) &&
			(!holderFilter.value || e.employee === holderFilter.value) &&
			(!accountFilter.value || e.expense_account === accountFilter.value) &&
			inPeriod(e.date) &&
			(!term ||
				(e.description || "").toLowerCase().includes(term) ||
				holderName(e).toLowerCase().includes(term) ||
				projectName(e).toLowerCase().includes(term) ||
				(e.expense_account || "").toLowerCase().includes(term) ||
				amountMatches(e, term) ||
				e.name.toLowerCase().includes(term))
	);
	return applySort(rows);
});
const myExpenses = computed(() =>
	applySort(
		myExpensesAll.value.filter(
			(e) =>
				inPeriod(e.date) &&
				(!accountFilter.value || e.expense_account === accountFilter.value)
		)
	)
);

// Client-side pagers for the three bespoke expense tables (they render raw <table>s, not DeskList).
const toSubmitPager = usePagination(toSubmit);
const allExpensesPager = usePagination(allExpenses);
const myExpensesPager = usePagination(myExpenses);
// A new filter starts again from page 1 (the pagers only clamp when the row set shrinks).
watch([search, statusFilter, holderFilter, accountFilter, from, to], () => {
	allExpensesPager.page = 1;
	myExpensesPager.page = 1;
});

// --- detail modal ---
const detail = ref(null);
async function openDetail(e) {
	detail.value = e; // show list data immediately
	// Enrich with the full entry so the Receipt section has the native document attachments
	// (what the mobile app and Desk use) and not just the legacy per-line field.
	const full = await getExpense(e.name).catch(() => null);
	if (full && detail.value?.name === e.name) detail.value = { ...e, ...full };
}
function closeDetail() {
	detail.value = null;
}

// --- docstatus actions ---
async function refresh() {
	await loadExpenses();
	loadContext();
	if (detail.value)
		detail.value = expenses.value.find((e) => e.name === detail.value.name) || null;
}
async function onSubmit(e) {
	const ok = await confirmDialog({
		title: __("Submit expense?"),
		message: __(
			'Submit "{0}" ({1})? Submitting posts it — it will hit the {2} balance and the reports.',
			[e.description, fmtINR(e.amount), e.source]
		),
		confirmLabel: __("Submit"),
	});
	if (!ok) return;
	try {
		await submitExpense(e.name);
		await refresh();
		showToast(__("Submitted — Journal Entry posted."));
	} catch (err) {
		showToast(err.message || __("Submit failed"), "error");
	}
}
async function onCancel(e) {
	const ok = await confirmDialog({
		title: __("Cancel expense?"),
		message: __(
			'Cancel "{0}" ({1})? Its effect on balances and reports is reversed. A cancelled expense can then be deleted.',
			[e.description, fmtINR(e.amount)]
		),
		confirmLabel: __("Cancel expense"),
		cancelLabel: __("Keep"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await cancelExpense(e.name);
		await refresh();
		showToast(__("Cancelled — Journal Entry reversed."));
	} catch (err) {
		showToast(err.message || __("Cancel failed"), "error");
	}
}
async function onDelete(e) {
	const ok = await confirmDialog({
		title: __("Delete expense?"),
		message:
			e.status === "Cancelled"
				? __('Permanently delete "{0}" ({1}) — already cancelled, no balance impact?', [
						e.description,
						fmtINR(e.amount),
				  ])
				: __('Permanently delete "{0}" ({1})?', [e.description, fmtINR(e.amount)]),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await cancelExpense(e.name);
		if (detail.value?.name === e.name) closeDetail();
		await refresh();
		showToast(__("Deleted."));
	} catch (err) {
		showToast(err.message || __("Delete failed"), "error");
	}
}

// --- create / edit form modal ---
const PAID_FROM = [
	{ value: "petty", label: __("Petty Cash") },
	{ value: "company", label: __("Company") },
];
// Paying straight from a company account is a finance action — only approvers (admins / Accountant)
// may choose it; everyone else is restricted to the petty-cash float. The backend enforces the same.
const paidFromOptions = computed(() =>
	canVerify.value ? PAID_FROM : PAID_FROM.filter((p) => p.value === "petty")
);
const modalOpen = ref(false);
const editingId = ref(null);
const form = reactive({
	date: "",
	amount: null,
	description: "",
	project: "",
	expense_account: "",
	cost_code: null,
	paid_from: "petty",
	company_account: "",
	employee: "",
	attachment: "",
	uploading: false,
	saving: false,
});
function resetForm() {
	Object.assign(form, {
		date: new Date().toISOString().slice(0, 10),
		amount: null,
		description: "",
		project: "",
		expense_account: "",
		cost_code: null,
		paid_from: "petty",
		company_account: "",
		employee: "",
		attachment: "",
		uploading: false,
		saving: false,
	});
}

// Bank/Cash accounts for the Company-paid source — the active (default) company, excluding
// Petty Cash. Petty-cash spend needs no account: it Crs the holder's float.
const payAccounts = ref([]);
async function loadPayAccounts() {
	try {
		payAccounts.value = await listExpensePayAccounts(activeCompany.value);
	} catch {
		payAccounts.value = [];
	}
}
function onPaidFromChange() {
	if (form.paid_from === "company" && !payAccounts.value.length) loadPayAccounts();
}

function openNew() {
	editingId.value = null;
	resetForm();
	payAccounts.value = [];
	modalOpen.value = true;
}
async function openEdit(e) {
	editingId.value = e.name;
	resetForm();
	// The list row only carries the cost-code label; fetch the full entry so the picker
	// binds the { type, group_code, item_code, label } object and edits round-trip.
	const full = await getExpense(e.name).catch(() => null);
	const row = full?.rows?.[0] || {};
	Object.assign(form, {
		date: e.date,
		amount: e.amount,
		description: e.description,
		project: e.project,
		expense_account: row.expense_account || e.expense_account || "",
		cost_code: row.cost_code || null,
		paid_from: e.source === "Company" ? "company" : "petty",
		company_account: e.source === "Company" ? e.payment_account || "" : "",
		employee: e.employee || "",
		attachment: e.attachment || "",
	});
	closeDetail();
	if (form.paid_from === "company") loadPayAccounts();
	modalOpen.value = true;
}
async function uploadReceipt(ev) {
	const file = ev.target.files?.[0];
	if (!file) return;
	form.uploading = true;
	try {
		const handler = new FileUploadHandler();
		const r = await handler.upload(file, { private: true });
		const url = r?.file_url || r?.message?.file_url || "";
		if (!url) throw new Error("no url");
		form.attachment = url;
		showToast(__("Receipt attached."));
	} catch {
		showToast(__("Upload failed."), "error");
	} finally {
		form.uploading = false;
		if (ev.target) ev.target.value = "";
	}
}
async function save() {
	if (!form.description.trim()) return showToast(__("Description is required."), "error");
	if (!(Number(form.amount) > 0))
		return showToast(__("Enter an amount greater than zero."), "error");
	if (!form.project) return showToast(__("Pick a project."), "error");
	if (!form.expense_account) return showToast(__("Pick an expense account."), "error");
	if (form.paid_from === "company" && !form.company_account)
		return showToast(__("Pick the company account to pay from."), "error");
	form.saving = true;
	try {
		await saveExpense({
			name: editingId.value || undefined,
			project: form.project,
			date: form.date,
			paid_from: form.paid_from,
			company_account: form.paid_from === "company" ? form.company_account : undefined,
			employee:
				canVerify.value && form.paid_from === "petty"
					? form.employee || undefined
					: undefined,
			rows: [
				{
					expense_account: form.expense_account,
					cost_code: form.cost_code,
					amount: form.amount,
					description: form.description,
					attachment: form.attachment,
				},
			],
		});
		modalOpen.value = false;
		await refresh();
		showToast(editingId.value ? __("Expense updated.") : __("Expense saved."));
	} catch (err) {
		showToast(err.message || __("Failed to save"), "error");
	} finally {
		form.saving = false;
	}
}

const expenseAccountFilters = computed(() => [
	["root_type", "=", "Expense"],
	["is_group", "=", 0],
	...accountCompanyFilter.value,
]);
</script>

<template>
	<DeskPage :title="__('Expenses')" :breadcrumbs="breadcrumbs">
		<div class="space-y-4">
			<div class="flex items-center justify-between gap-3">
				<div class="text-sm text-ink-600">
					{{ __("Log site spend. It hits balances & reports once") }}
					<span class="font-medium">{{ __("Submitted") }}</span
					>.
				</div>
				<button
					v-if="canCreate('expense') && canLog"
					type="button"
					class="text-xs desk-save-btn whitespace-nowrap"
					@click="openNew"
				>
					{{ __("+ New expense") }}
				</button>
			</div>

			<div
				v-if="canCreate('expense') && !canLog"
				class="bg-warning-50 border border-warning-200 rounded-lg px-4 py-3 text-sm text-warning-700"
			>
				{{
					__(
						"Your user account isn't linked to an Employee, so spend can't be logged. Ask an administrator to set the Employee's User ID."
					)
				}}
			</div>

			<!-- Tab strip -->
			<div
				class="border-b border-ink-200 flex gap-4 text-xs overflow-x-auto overflow-y-hidden"
			>
				<button
					v-for="t in tabs"
					:key="t.id"
					type="button"
					class="pb-2 -mb-px border-b-2 transition-colors whitespace-nowrap"
					:class="
						activeTab === t.id
							? 'border-brand-600 text-brand-700 font-medium'
							: 'border-transparent text-ink-500 hover:text-ink-800'
					"
					@click="tab = t.id"
				>
					{{ t.label
					}}<span
						v-if="t.count != null"
						class="ms-1"
						:class="t.count > 0 ? 'text-warning-700 font-semibold' : 'text-ink-400'"
						>({{ t.count }})</span
					>
				</button>
			</div>

			<!-- To Submit queue -->
			<div v-if="activeTab === 'queue'">
				<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
					<table v-if="toSubmit.length" class="w-full text-xs">
						<thead
							class="text-ink-500 uppercase tracking-wider text-[10px] border-b border-ink-200 bg-ink-50"
						>
							<tr>
								<th class="text-start px-4 py-2">{{ __("Date") }}</th>
								<th class="text-start px-4 py-2">{{ __("Description") }}</th>
								<th class="text-start px-4 py-2">{{ __("By") }}</th>
								<th class="text-start px-4 py-2">{{ __("Source") }}</th>
								<th class="text-start px-4 py-2">{{ __("Account") }}</th>
								<th class="text-end px-4 py-2">{{ __("Amount") }}</th>
								<th class="px-4 py-2"></th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="e in toSubmitPager.pagedRows"
								:key="e.name"
								class="border-b border-ink-100 last:border-0 hover:bg-brand-50/40 cursor-pointer"
								@click="openDetail(e)"
							>
								<td class="px-4 py-2.5 text-ink-500">{{ fmtDate(e.date) }}</td>
								<td class="px-4 py-2.5 text-ink-900">
									{{ e.description
									}}<span v-if="e.has_attachment" class="ms-1 text-ink-400"
										>📎</span
									>
									<div class="text-[10px] text-ink-400">
										{{ projectName(e) }}
									</div>
								</td>
								<td class="px-4 py-2.5 text-ink-700">
									<div class="flex items-center gap-1.5">
										<UserAvatar :name="holderName(e)" size="xs" /><span>{{
											holderName(e)
										}}</span
										><span
											v-if="e.raised_for_me"
											class="text-[10px] px-1.5 py-0.5 rounded-full bg-brand-50 text-brand-700 whitespace-nowrap"
											:title="
												__('Raised for you by {0}', [
													e.raised_by_name || e.raised_by,
												])
											"
											>{{ __("Raised for you") }}</span
										>
									</div>
								</td>
								<td class="px-4 py-2.5">
									<span
										class="text-[10px] px-1.5 py-0.5 rounded-full whitespace-nowrap"
										:class="sourceChipClass(e.source)"
										>{{ __(e.source) }}</span
									>
								</td>
								<td class="px-4 py-2.5 text-ink-600">
									{{ e.expense_account || e.cost_code || "—" }}
								</td>
								<td
									class="px-4 py-2.5 text-end tabular-nums font-medium text-ink-900"
								>
									{{ fmtINR(e.amount) }}
								</td>
								<td class="px-4 py-2.5 text-end">
									<button
										type="button"
										class="desk-save-btn"
										@click.stop="onSubmit(e)"
									>
										{{ __("Submit") }}
									</button>
								</td>
							</tr>
						</tbody>
					</table>
					<div v-else class="px-4 py-10 text-center text-xs text-ink-400 italic">
						{{
							loading ? __("Loading…") : __("No draft expenses awaiting submission.")
						}}
					</div>
					<DeskPaginationFooter :pager="toSubmitPager" />
				</section>
				<DeskListCount :pager="toSubmitPager" />
			</div>

			<!-- All Expenses -->
			<template v-else-if="activeTab === 'all'">
				<div class="flex items-center gap-2 flex-wrap">
					<input
						v-model="search"
						type="text"
						:placeholder="__('Search description, holder, project, account, amount…')"
						class="text-xs px-2.5 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400 w-72 max-w-full"
					/>
					<select
						v-model="statusFilter"
						class="text-xs px-2 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
					>
						<option value="">{{ __("All statuses") }}</option>
						<option value="Draft">{{ __("Draft") }}</option>
						<option value="Submitted">{{ __("Submitted") }}</option>
						<option value="Cancelled">{{ __("Cancelled") }}</option>
					</select>
					<div class="w-48" data-test="filter-holder">
						<DeskSearchableSelect
							v-model="holderFilter"
							:options="holderOptions"
							allow-clear
							:placeholder="__('All holders')"
							:search-placeholder="__('Search holders…')"
						/>
					</div>
					<div class="w-56" data-test="filter-account">
						<DeskSearchableSelect
							v-model="accountFilter"
							:options="allAccountOptions"
							allow-clear
							:placeholder="__('All accounts')"
							:search-placeholder="__('Search accounts…')"
						/>
					</div>
					<div class="flex items-center gap-1.5">
						<span
							class="text-[11px] uppercase tracking-wider text-ink-500 font-medium"
							>{{ __("From") }}</span
						>
						<input
							v-model="from"
							type="date"
							class="text-xs px-2 py-1 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
						/>
						<span
							class="text-[11px] uppercase tracking-wider text-ink-500 font-medium"
							>{{ __("To") }}</span
						>
						<input
							v-model="to"
							type="date"
							class="text-xs px-2 py-1 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
						/>
					</div>
					<div class="flex items-center gap-1.5">
						<span
							class="text-[11px] uppercase tracking-wider text-ink-500 font-medium"
							>{{ __("Sort") }}</span
						>
						<select
							v-model="sortBy"
							class="text-xs px-2 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
						>
							<option v-for="o in SORT_OPTIONS" :key="o.key" :value="o.key">
								{{ o.label }}
							</option>
						</select>
					</div>
					<button
						v-if="hasFilters"
						type="button"
						class="text-[11px] text-danger-600 hover:underline"
						@click="clearFilters"
					>
						{{ __("Clear filters") }}
					</button>
					<span class="text-[11px] text-ink-400 ms-auto">{{
						__(allExpenses.length === 1 ? "{0} expense" : "{0} expenses", [
							allExpenses.length,
						])
					}}</span>
				</div>
				<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
					<table v-if="allExpenses.length" class="w-full text-xs">
						<thead
							class="text-ink-500 uppercase tracking-wider text-[10px] border-b border-ink-200 bg-ink-50"
						>
							<tr>
								<th class="text-start px-4 py-2">{{ __("Date") }}</th>
								<th class="text-start px-4 py-2">{{ __("Description") }}</th>
								<th class="text-start px-4 py-2">{{ __("By") }}</th>
								<th class="text-start px-4 py-2">{{ __("Source") }}</th>
								<th class="text-start px-4 py-2">{{ __("Account") }}</th>
								<th class="text-end px-4 py-2">{{ __("Amount") }}</th>
								<th class="text-start px-4 py-2">{{ __("Status") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="e in allExpensesPager.pagedRows"
								:key="e.name"
								class="border-b border-ink-100 last:border-0 hover:bg-brand-50/30 cursor-pointer"
								@click="openDetail(e)"
							>
								<td class="px-4 py-2.5 text-ink-500">{{ fmtDate(e.date) }}</td>
								<td class="px-4 py-2.5 text-ink-900">
									{{ e.description
									}}<span v-if="e.has_attachment" class="ms-1 text-ink-400"
										>📎</span
									>
									<div class="text-[10px] text-ink-400">
										{{ projectName(e) }}
									</div>
								</td>
								<td class="px-4 py-2.5 text-ink-700">
									<div class="flex items-center gap-1.5">
										<UserAvatar :name="holderName(e)" size="xs" /><span>{{
											holderName(e)
										}}</span
										><span
											v-if="e.raised_for_me"
											class="text-[10px] px-1.5 py-0.5 rounded-full bg-brand-50 text-brand-700 whitespace-nowrap"
											:title="
												__('Raised for you by {0}', [
													e.raised_by_name || e.raised_by,
												])
											"
											>{{ __("Raised for you") }}</span
										>
									</div>
								</td>
								<td class="px-4 py-2.5">
									<span
										class="text-[10px] px-1.5 py-0.5 rounded-full whitespace-nowrap"
										:class="sourceChipClass(e.source)"
										>{{ __(e.source) }}</span
									>
								</td>
								<td class="px-4 py-2.5 text-ink-600">
									{{ e.expense_account || e.cost_code || "—" }}
								</td>
								<td
									class="px-4 py-2.5 text-end tabular-nums font-medium text-ink-900"
								>
									{{ fmtINR(e.amount) }}
								</td>
								<td class="px-4 py-2.5">
									<StatusBadge :status="e.status" size="xs" />
								</td>
							</tr>
						</tbody>
					</table>
					<div v-else class="px-4 py-10 text-center text-xs text-ink-400 italic">
						{{ __("No expenses match.") }}
					</div>
					<DeskPaginationFooter :pager="allExpensesPager" />
				</section>
				<DeskListCount :pager="allExpensesPager" />
			</template>

			<!-- My Expenses -->
			<template v-else-if="activeTab === 'mine'">
				<div class="flex items-center gap-2 flex-wrap">
					<div class="w-56" data-test="filter-account">
						<DeskSearchableSelect
							v-model="accountFilter"
							:options="myAccountOptions"
							allow-clear
							:placeholder="__('All accounts')"
							:search-placeholder="__('Search accounts…')"
						/>
					</div>
					<div class="flex items-center gap-1.5">
						<span
							class="text-[11px] uppercase tracking-wider text-ink-500 font-medium"
							>{{ __("From") }}</span
						>
						<input
							v-model="from"
							type="date"
							class="text-xs px-2 py-1 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
						/>
						<span
							class="text-[11px] uppercase tracking-wider text-ink-500 font-medium"
							>{{ __("To") }}</span
						>
						<input
							v-model="to"
							type="date"
							class="text-xs px-2 py-1 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
						/>
					</div>
					<div class="flex items-center gap-1.5">
						<span
							class="text-[11px] uppercase tracking-wider text-ink-500 font-medium"
							>{{ __("Sort") }}</span
						>
						<select
							v-model="sortBy"
							class="text-xs px-2 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
						>
							<option v-for="o in SORT_OPTIONS" :key="o.key" :value="o.key">
								{{ o.label }}
							</option>
						</select>
					</div>
					<button
						v-if="from || to || accountFilter"
						type="button"
						class="text-[11px] text-danger-600 hover:underline"
						@click="
							from = '';
							to = '';
							accountFilter = '';
						"
					>
						{{ __("Clear") }}
					</button>
					<span class="text-[11px] text-ink-400 ms-auto">{{
						__(myExpenses.length === 1 ? "{0} expense" : "{0} expenses", [
							myExpenses.length,
						])
					}}</span>
				</div>
				<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
					<table v-if="myExpenses.length" class="w-full text-xs">
						<thead
							class="text-ink-500 uppercase tracking-wider text-[10px] border-b border-ink-200 bg-ink-50"
						>
							<tr>
								<th class="text-start px-4 py-2">{{ __("Date") }}</th>
								<th class="text-start px-4 py-2">{{ __("Description") }}</th>
								<th class="text-start px-4 py-2">{{ __("Project") }}</th>
								<th class="text-start px-4 py-2">{{ __("Source") }}</th>
								<th class="text-start px-4 py-2">{{ __("Account") }}</th>
								<th class="text-end px-4 py-2">{{ __("Amount") }}</th>
								<th class="text-start px-4 py-2">{{ __("Status") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="e in myExpensesPager.pagedRows"
								:key="e.name"
								class="border-b border-ink-100 last:border-0 hover:bg-brand-50/30 cursor-pointer"
								@click="openDetail(e)"
							>
								<td class="px-4 py-2.5 text-ink-500">{{ fmtDate(e.date) }}</td>
								<td class="px-4 py-2.5 text-ink-900">
									{{ e.description
									}}<span v-if="e.has_attachment" class="ms-1 text-ink-400"
										>📎</span
									>
								</td>
								<td class="px-4 py-2.5 text-ink-500">{{ projectName(e) }}</td>
								<td class="px-4 py-2.5">
									<span
										class="text-[10px] px-1.5 py-0.5 rounded-full whitespace-nowrap"
										:class="sourceChipClass(e.source)"
										>{{ __(e.source) }}</span
									>
								</td>
								<td class="px-4 py-2.5 text-ink-600">
									{{ e.expense_account || e.cost_code || "—" }}
								</td>
								<td
									class="px-4 py-2.5 text-end tabular-nums font-medium text-ink-900"
								>
									{{ fmtINR(e.amount) }}
								</td>
								<td class="px-4 py-2.5">
									<StatusBadge :status="e.status" size="xs" />
								</td>
							</tr>
						</tbody>
					</table>
					<div v-else class="px-4 py-10 text-center text-xs text-ink-400 italic">
						{{ loading ? __("Loading…") : __("You haven't logged any expenses.") }}
					</div>
					<DeskPaginationFooter :pager="myExpensesPager" />
				</section>
				<DeskListCount :pager="myExpensesPager" />
			</template>

			<!-- Detail modal -->
			<div
				v-if="detail"
				class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6 overflow-y-auto"
				@click.self="closeDetail"
			>
				<div
					class="bg-white border border-ink-200 w-full max-w-lg shadow-xl rounded-xl flex flex-col"
					style="max-height: 88vh"
					@click.stop
				>
					<header
						class="px-4 py-3 border-b border-ink-200 flex items-center justify-between flex-shrink-0"
					>
						<div class="flex items-center gap-2 min-w-0">
							<h2 class="text-sm font-semibold text-ink-900 truncate">
								{{ detail.description }}
							</h2>
							<StatusBadge :status="detail.status" size="xs" />
						</div>
						<button
							type="button"
							class="text-ink-400 hover:text-ink-900 flex-shrink-0"
							@click="closeDetail"
						>
							✕
						</button>
					</header>
					<div class="px-4 py-4 overflow-y-auto flex-1 space-y-4">
						<div
							class="flex items-center justify-between bg-ink-50 rounded-lg px-4 py-3"
						>
							<div
								class="text-[11px] uppercase tracking-wider text-ink-500 font-medium"
							>
								{{ __("Amount") }}
							</div>
							<div class="text-xl font-semibold text-ink-900 tabular-nums">
								{{ fmtINR(detail.amount) }}
							</div>
						</div>
						<div class="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
							<div>
								<div
									class="text-[10px] uppercase tracking-wider text-ink-500 font-medium"
								>
									{{ __("Date") }}
								</div>
								<div class="text-ink-900 mt-0.5">{{ fmtDate(detail.date) }}</div>
							</div>
							<div>
								<div
									class="text-[10px] uppercase tracking-wider text-ink-500 font-medium"
								>
									{{ __("Holder") }}
								</div>
								<div class="mt-0.5 flex items-center gap-1.5">
									<UserAvatar :name="holderName(detail)" size="xs" /><span
										class="text-ink-900"
										>{{ holderName(detail) }}</span
									>
								</div>
							</div>
							<div>
								<div
									class="text-[10px] uppercase tracking-wider text-ink-500 font-medium"
								>
									{{ __("Project") }}
								</div>
								<div class="text-ink-900 mt-0.5">{{ projectName(detail) }}</div>
							</div>
							<div>
								<div
									class="text-[10px] uppercase tracking-wider text-ink-500 font-medium"
								>
									{{ __("Paid from") }}
								</div>
								<div class="mt-0.5">
									<span
										class="text-[10px] px-1.5 py-0.5 rounded-full"
										:class="sourceChipClass(detail.source)"
										>{{ __(detail.source) }}</span
									>
								</div>
							</div>
							<div>
								<div
									class="text-[10px] uppercase tracking-wider text-ink-500 font-medium"
								>
									{{ __("Expense account") }}
								</div>
								<div class="text-ink-900 mt-0.5">
									{{ detail.expense_account || "—" }}
								</div>
							</div>
							<div>
								<div
									class="text-[10px] uppercase tracking-wider text-ink-500 font-medium"
								>
									{{ __("Cost code") }}
								</div>
								<div class="text-ink-900 mt-0.5">
									{{ detail.cost_code || "—" }}
								</div>
							</div>
						</div>
						<div>
							<div
								class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1.5"
							>
								{{ __("Receipt") }}
							</div>
							<div
								v-if="detail.attachments && detail.attachments.length"
								class="flex flex-col gap-1 items-start"
							>
								<a
									v-for="(a, i) in detail.attachments"
									:key="a.file_url || i"
									:href="a.file_url"
									target="_blank"
									rel="noopener"
									class="text-xs text-brand-700 hover:underline truncate max-w-full"
									>{{ a.file_name || __("View receipt") }}</a
								>
							</div>
							<a
								v-else-if="detail.attachment"
								:href="detail.attachment"
								target="_blank"
								rel="noopener"
								class="text-xs text-brand-700 hover:underline"
								>{{ __("View receipt") }}</a
							>
							<div v-else class="text-xs text-ink-400 italic">
								{{ __("No receipt attached.") }}
							</div>
						</div>
						<div
							v-if="detail.status === 'Cancelled'"
							class="px-3 py-2 bg-danger-50 border border-danger-200 rounded-md text-[11px] text-danger-700"
						>
							{{
								__(
									"Cancelled — this expense no longer affects balances or reports. It can be deleted."
								)
							}}
						</div>
					</div>
					<footer
						class="px-4 py-3 border-t border-ink-200 flex items-center justify-between gap-2 flex-shrink-0"
					>
						<div class="flex items-center gap-2">
							<button
								v-if="
									(detail.status === 'Draft' ||
										(detail.status === 'Cancelled' && canVerify)) &&
									canDelete('expense')
								"
								type="button"
								class="text-xs px-2.5 py-1.5 text-danger-600 hover:underline"
								@click="onDelete(detail)"
							>
								{{ __("Delete") }}
							</button>
						</div>
						<div class="flex items-center gap-2">
							<button
								type="button"
								class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
								@click="closeDetail"
							>
								{{ __("Close") }}
							</button>
							<button
								v-if="detail.status === 'Draft' && canEdit('expense')"
								type="button"
								class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
								@click="openEdit(detail)"
							>
								{{ __("Edit") }}
							</button>
							<button
								v-if="detail.status === 'Draft' && canVerify"
								type="button"
								class="text-xs desk-save-btn"
								@click="onSubmit(detail)"
							>
								{{ __("Submit") }}
							</button>
							<button
								v-if="detail.status === 'Submitted' && canVerify"
								type="button"
								class="text-xs px-3 py-1.5 border border-warning-300 bg-warning-50 hover:bg-warning-100 text-warning-700 font-medium rounded-md"
								@click="onCancel(detail)"
							>
								{{ __("Cancel") }}
							</button>
						</div>
					</footer>
				</div>
			</div>

			<!-- Create / edit form modal -->
			<div
				v-if="modalOpen"
				class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6 overflow-y-auto"
				@click.self="modalOpen = false"
			>
				<div
					class="bg-white border border-ink-200 w-full max-w-lg shadow-xl rounded-xl"
					@click.stop
				>
					<header
						class="px-4 py-3 border-b border-ink-200 flex items-center justify-between"
					>
						<h2 class="text-sm font-semibold text-ink-900">
							{{ editingId ? __("Edit expense") : __("New expense") }}
						</h2>
						<button
							type="button"
							class="text-ink-400 hover:text-ink-900"
							@click="modalOpen = false"
						>
							✕
						</button>
					</header>
					<div class="px-4 py-4 space-y-3">
						<div class="grid grid-cols-2 gap-3">
							<DeskField :label="__('Date')"
								><DeskInput v-model="form.date" type="date"
							/></DeskField>
							<DeskField :label="__('Amount')" required
								><DeskInput
									v-model.number="form.amount"
									type="number"
									min="0"
									placeholder="0"
							/></DeskField>
						</div>
						<DeskField :label="__('Description')" required
							><DeskInput
								v-model="form.description"
								:placeholder="__('What was bought?')"
						/></DeskField>
						<DeskField :label="__('Project')" required
							><DeskLinkPicker
								v-model="form.project"
								doctype="Project"
								label-field="project_name"
								value-field="name"
								:filters="companyFilter"
								:placeholder="__('Pick a project…')"
						/></DeskField>
						<div class="grid grid-cols-2 gap-3">
							<DeskField :label="__('Expense account')" required
								><DeskLinkPicker
									v-model="form.expense_account"
									doctype="Account"
									label-field="name"
									value-field="name"
									:filters="expenseAccountFilters"
									:placeholder="__('Pick an account…')"
							/></DeskField>
							<DeskField :label="__('Cost code')">
								<CostCodePicker
									v-model="form.cost_code"
									:project-id="form.project"
									:placeholder="__('— Pick cost code —')"
								/>
							</DeskField>
						</div>
						<div class="grid grid-cols-2 gap-3">
							<DeskField :label="__('Paid from')">
								<DeskSelect
									v-model="form.paid_from"
									@update:model-value="onPaidFromChange"
									><option
										v-for="p in paidFromOptions"
										:key="p.value"
										:value="p.value"
									>
										{{ p.label }}
									</option></DeskSelect
								>
							</DeskField>
							<DeskField
								v-if="form.paid_from === 'company'"
								:label="__('Company account')"
								required
							>
								<DeskSelect v-model="form.company_account">
									<option value="" disabled>{{ __("Pick an account…") }}</option>
									<option v-for="a in payAccounts" :key="a.name" :value="a.name">
										{{ a.name }}
									</option>
								</DeskSelect>
							</DeskField>
						</div>
						<DeskField
							v-if="canVerify && form.paid_from === 'petty'"
							:label="__('Holder (petty cash float)')"
						>
							<DeskLinkPicker
								v-model="form.employee"
								doctype="Employee"
								label-field="employee_name"
								value-field="name"
								:filters="companyFilter"
								:placeholder="__('Defaults to you…')"
							/>
						</DeskField>
						<p
							v-if="form.paid_from === 'petty'"
							class="text-[11px] text-ink-500 -mt-1"
						>
							{{
								__(
									"Paid from the holder's petty-cash float. If they fronted the money themselves, this simply pushes their balance negative — the amount owed back to them, settled on the next disbursement."
								)
							}}
						</p>
						<DeskField :label="__('Receipt (optional)')">
							<label
								class="inline-flex items-center gap-2 text-xs cursor-pointer px-2.5 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 rounded-md"
								:class="form.attachment ? 'text-success-700' : 'text-ink-700'"
							>
								{{
									form.uploading
										? __("Uploading…")
										: form.attachment
										? __("✓ Receipt attached")
										: __("📷 Attach receipt")
								}}
								<input
									type="file"
									class="hidden"
									accept="image/*,application/pdf"
									@change="uploadReceipt($event)"
								/>
							</label>
						</DeskField>
					</div>
					<footer
						class="px-4 py-3 border-t border-ink-200 flex items-center justify-end gap-2"
					>
						<button
							type="button"
							class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
							@click="modalOpen = false"
						>
							{{ __("Cancel") }}
						</button>
						<button
							type="button"
							class="text-xs desk-save-btn"
							:disabled="form.saving"
							@click="save"
						>
							{{
								form.saving
									? __("Saving…")
									: editingId
									? __("Save")
									: __("Save as draft")
							}}
						</button>
					</footer>
				</div>
			</div>
		</div>
	</DeskPage>
</template>

<style scoped>
/* CTA buttons read black-on-green in dark mode (prototype). The shared .desk-save-btn is
   green-bg/white-text in dark; scope the black text to this view for now. */
html.dark .desk-save-btn {
	color: #0f172a;
}
</style>

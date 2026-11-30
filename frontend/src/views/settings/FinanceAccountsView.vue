<script setup>
// S229 — Settings › Bank & Cash Accounts. Master for the finance accounts that surface
// across Project Finance (Overview card, disburse / receive / pay modals, Cash & Bank
// statement). Backed by ERPNext Account (Bank / Cash). The opening balance is posted to the
// ledger as an Opening Journal Entry on its opening date, so the current balance is the GL
// balance, the figure ERPNext's Balance Sheet shows. Only the opening balance is editable here.
import { ref, computed, watch } from "vue";
import { RouterLink } from "vue-router";
import { useDataStore } from "@/stores";
import { useActiveCompany } from "@/composables/useActiveCompany";
import { __ } from "@/utils/translate";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskPaginationFooter from "@/components/desk/DeskPaginationFooter.vue";
import DeskListCount from "@/components/desk/DeskListCount.vue";
import { usePagination } from "@/composables/usePagination";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { fmtDate, fmtINR } from "@/utils/format";
import { todayISO } from "@/data/rfqApi";
import { useConfirm } from "@/composables/useConfirm";
import {
	listFinanceAccounts,
	saveFinanceAccount,
	deleteFinanceAccount,
} from "@/data/financeAccountApi";

const store = useDataStore();
const confirmDialog = useConfirm();
// Scope the list to the working company (default when awareness is off, selected when on) so a
// site that carries more than one company's ledgers never lists another company's accounts here.
const activeCompany = useActiveCompany();

const canManage = computed(() => store.isAdmin);

const accounts = ref([]);
const loading = ref(true);
const loadError = ref("");
// Page the register like every other list (the footer only appears past the smallest page size).
const pager = usePagination(accounts);

async function reload() {
	loading.value = true;
	loadError.value = "";
	try {
		accounts.value = await listFinanceAccounts(activeCompany.value);
	} catch (err) {
		loadError.value = err.message || __("Failed to load accounts.");
	} finally {
		loading.value = false;
	}
}
// immediate covers first load; re-runs when the company resolves post-boot or the user switches.
watch(activeCompany, reload, { immediate: true });

const hasPettyCash = computed(() => accounts.value.some((a) => a.type === "Petty Cash"));

const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Settings"), to: "/settings" },
	{ label: __("Bank & Cash Accounts") },
];

// --- add/edit modal ---
const modalOpen = ref(false);
const editingId = ref(null);
const form = ref(blank());
const error = ref("");
const saving = ref(false);

function blank() {
	return { name: "", type: "Bank", account_no: "", opening_balance: null, opening_date: "" };
}
function openNew() {
	editingId.value = null;
	form.value = blank();
	error.value = "";
	modalOpen.value = true;
}
function openEdit(acc) {
	editingId.value = acc.id;
	form.value = {
		name: acc.name,
		type: acc.type,
		account_no: acc.account_no || "",
		opening_balance: acc.opening_balance,
		opening_date: acc.opening_date || "",
	};
	error.value = "";
	modalOpen.value = true;
}
async function save() {
	if (!form.value.name.trim()) {
		error.value = __("Account name is required.");
		return;
	}
	saving.value = true;
	error.value = "";
	try {
		await saveFinanceAccount({
			account: editingId.value || undefined,
			name: form.value.name.trim(),
			type: form.value.type,
			account_no: form.value.account_no || "",
			opening_balance: form.value.opening_balance || 0,
			opening_date: form.value.opening_date || undefined,
		});
		modalOpen.value = false;
		await reload();
	} catch (err) {
		error.value = err.message || __("Failed to save the account.");
	} finally {
		saving.value = false;
	}
}
async function del(acc) {
	const ok = await confirmDialog({
		title: __("Delete account?"),
		message: __('Delete "{0}"? Accounts with recorded movements can\'t be deleted.', [
			acc.name,
		]),
		confirmLabel: __("Delete"),
		danger: true,
	});
	if (!ok) return;
	try {
		await deleteFinanceAccount(acc.id);
		await reload();
	} catch (err) {
		loadError.value = err.message || __("Failed to delete the account.");
	}
}
</script>

<template>
	<DeskPage
		:title="__('Bank & Cash Accounts')"
		:subtitle="__('Accounts shown across Project Finance — balances derive from movements')"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<button v-if="canManage" type="button" class="desk-save-btn !text-xs" @click="openNew">
				+ {{ __("New Account") }}
			</button>
		</template>

		<div
			v-if="!canManage"
			class="bg-warning-50 border border-warning-200 rounded-lg px-4 py-6 text-sm text-warning-700"
		>
			{{ __("You don't have permission to manage finance accounts.") }}
		</div>

		<template v-else>
			<div
				v-if="loadError"
				class="bg-danger-50 border border-danger-200 rounded-lg px-4 py-4 text-sm text-danger-700 mb-3"
			>
				{{ loadError }}
			</div>
			<!-- Petty cash issue, expenses and the Petty Cash statement post to/from this float. -->
			<div
				v-if="!loading && !loadError && !hasPettyCash"
				class="bg-warning-50 border border-warning-200 rounded-lg px-4 py-3 text-xs text-warning-800 mb-3"
				data-test="no-petty-cash"
			>
				<span class="font-medium">{{ __("No Petty Cash account is set.") }}</span>
				{{
					__(
						"Petty cash issue, expenses and the Petty Cash statement need one. Add a Petty Cash account here, or choose one in"
					)
				}}
				<RouterLink to="/settings/core" class="underline">{{
					__("BuildSuite Core Settings")
				}}</RouterLink
				>.
			</div>

			<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
				<table class="w-full text-xs">
					<thead
						class="text-ink-500 uppercase tracking-wider text-[10px] border-b border-ink-200 bg-ink-50"
					>
						<tr>
							<th class="text-left px-4 py-2">{{ __("Account") }}</th>
							<th class="text-left px-4 py-2">{{ __("Type") }}</th>
							<th class="text-left px-4 py-2">{{ __("Account no.") }}</th>
							<th class="text-right px-4 py-2">{{ __("Opening balance") }}</th>
							<th class="text-right px-4 py-2">{{ __("Current balance") }}</th>
							<th class="px-4 py-2"></th>
						</tr>
					</thead>
					<tbody>
						<tr
							v-for="acc in pager.pagedRows"
							:key="acc.id"
							class="border-b border-ink-100 last:border-0 hover:bg-brand-50/30"
						>
							<td class="px-4 py-2.5">
								<div class="flex items-center gap-2">
									<div
										class="w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0"
										:class="
											acc.type === 'Bank'
												? 'bg-info-50 text-info-700'
												: 'bg-success-50 text-success-700'
										"
									>
										<svg
											width="16"
											height="16"
											viewBox="0 0 24 24"
											fill="none"
											stroke="currentColor"
											stroke-width="1.75"
											stroke-linecap="round"
											stroke-linejoin="round"
											v-html="
												getWorkspaceIconPath(
													acc.type === 'Bank'
														? 'building-2'
														: 'hand-coins'
												)
											"
										></svg>
									</div>
									<span class="text-ink-900 font-medium">{{ acc.name }}</span>
								</div>
							</td>
							<td class="px-4 py-2.5">
								<span
									class="text-[10px] px-1.5 py-0.5 rounded-full"
									:class="
										acc.type === 'Bank'
											? 'bg-info-50 text-info-700'
											: 'bg-success-50 text-success-700'
									"
									>{{ __(acc.type) }}</span
								>
							</td>
							<td class="px-4 py-2.5 font-mono text-ink-500">
								{{ acc.account_no || "—" }}
							</td>
							<td class="px-4 py-2.5 text-right tabular-nums text-ink-700">
								{{ fmtINR(acc.opening_balance) }}
								<span
									v-if="acc.opening_balance && acc.opening_date"
									class="block text-[10px] text-ink-400"
									>{{ __("as of {0}", [fmtDate(acc.opening_date)]) }}</span
								>
								<span
									v-if="!acc.opening_posted"
									class="block text-[10px] text-warning-700"
									:title="
										__(
											'Not in the ledger yet: open the account and save it to post the opening balance.'
										)
									"
									>{{ __("not in the ledger") }}</span
								>
							</td>
							<td
								class="px-4 py-2.5 text-right tabular-nums font-semibold text-ink-900"
							>
								{{ fmtINR(acc.current_balance) }}
							</td>
							<td class="px-4 py-2.5 text-right whitespace-nowrap">
								<button
									type="button"
									class="text-[11px] px-2 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
									@click="openEdit(acc)"
								>
									{{ __("Edit") }}
								</button>
								<button
									type="button"
									class="text-[11px] px-2 py-1 ml-1 text-danger-600 hover:underline"
									@click="del(acc)"
								>
									{{ __("Delete") }}
								</button>
							</td>
						</tr>
						<tr v-if="loading">
							<td colspan="6" class="px-4 py-10 text-center text-xs text-ink-400">
								{{ __("Loading accounts…") }}
							</td>
						</tr>
						<tr v-else-if="!accounts.length">
							<td
								colspan="6"
								class="px-4 py-10 text-center text-xs text-ink-400 italic"
							>
								{{ __("No accounts yet — add your bank and cash accounts.") }}
							</td>
						</tr>
					</tbody>
				</table>
				<DeskPaginationFooter :pager="pager" />
			</section>
			<DeskListCount :pager="pager" />

			<p class="text-[11px] text-ink-400 mt-3">
				{{
					__(
						"Current balance is the ledger balance: the opening balance (posted as an Opening Journal Entry) ± every recorded movement (receipts, payments, disbursements, advances). Accounts with history or an opening balance can't be deleted."
					)
				}}
			</p>
		</template>

		<!-- Add/edit modal -->
		<Teleport to="body">
			<div
				v-if="modalOpen"
				class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6"
				@click.self="modalOpen = false"
			>
				<div
					class="bg-white border border-ink-200 w-full max-w-md shadow-fp-lg rounded-xl"
					@click.stop
				>
					<header
						class="px-4 py-3 border-b border-ink-200 flex items-center justify-between"
					>
						<h2 class="text-sm font-semibold text-ink-900">
							{{ editingId ? __("Edit account") : __("New account") }}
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
						<div>
							<label
								class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
								>{{ __("Account name") }}
								<span class="text-danger-600">*</span></label
							>
							<input
								v-model="form.name"
								type="text"
								class="w-full text-sm px-2.5 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
								:placeholder="__('e.g. ICICI Current A/c')"
							/>
						</div>
						<div class="grid grid-cols-2 gap-3">
							<div>
								<label
									class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
									>{{ __("Type") }}</label
								>
								<select
									v-model="form.type"
									:disabled="!!editingId"
									class="w-full text-sm px-2.5 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400 disabled:bg-ink-50 disabled:text-ink-400"
								>
									<option value="Bank">{{ __("Bank") }}</option>
									<option value="Cash">{{ __("Cash") }}</option>
									<option value="Petty Cash">{{ __("Petty Cash") }}</option>
								</select>
							</div>
							<div>
								<label
									class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
									>{{ __("Opening balance") }}</label
								>
								<input
									v-model.number="form.opening_balance"
									type="number"
									class="w-full text-sm px-2.5 py-1.5 border border-ink-200 rounded-md text-right focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
									placeholder="0"
								/>
							</div>
						</div>
						<div v-if="form.opening_balance">
							<label
								class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
								>{{ __("Opening date") }}</label
							>
							<input
								v-model="form.opening_date"
								type="date"
								:max="todayISO()"
								class="w-full text-sm px-2.5 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
							/>
							<p class="text-[10px] text-ink-400 mt-1">
								{{
									__(
										"Posted to the ledger as an Opening Journal Entry on this date, against Temporary Opening. Leave empty for the start of the fiscal year, or the account's first movement if that is earlier."
									)
								}}
							</p>
						</div>
						<div v-if="form.type === 'Bank'">
							<label
								class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
								>{{ __("Account no.") }}
								<span class="text-ink-400 normal-case">{{
									__("(optional)")
								}}</span></label
							>
							<input
								v-model="form.account_no"
								type="text"
								class="w-full text-sm px-2.5 py-1.5 border border-ink-200 rounded-md font-mono focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
							/>
						</div>
						<div v-if="error" class="text-[11px] text-danger-600">{{ error }}</div>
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
							class="text-xs px-3 py-1.5 bg-brand-600 hover:bg-brand-700 text-white font-medium rounded-md disabled:opacity-50"
							:disabled="saving"
							@click="save"
						>
							{{ saving ? __("Saving…") : __("Save") }}
						</button>
					</footer>
				</div>
			</div>
		</Teleport>
	</DeskPage>
</template>

<script setup>
// Supplier picker for the Purchase Order, Supplier Quotation and Supplier Bill screens (and the
// RFQ pick). It searches a supplier by name or by one of its trades ("steel" finds the steel
// suppliers), shows each supplier's trades under its name, and offers "+ Create" to add a
// supplier with trades without leaving the form. The trade filter is a separate select on the
// screen (v-model:trade), so the picker matches the rest of the form.
import { computed, ref } from "vue";
import { onClickOutside } from "@vueuse/core";
import { addSupplier } from "@/data/suppliersApi";
import { __ } from "@/utils/translate";

const props = defineProps({
	modelValue: { type: String, default: "" },
	// [{ name, supplier_name, trades: [...] }] from supplier_trade_map.
	suppliers: { type: Array, default: () => [] },
	// The trade filter chosen on the screen ("" = all trades).
	trade: { type: String, default: "" },
	// Every enabled Material Trade name, for the create dialog's trade list.
	allTrades: { type: Array, default: () => [] },
	// Adds a Material Trade to the master; resolves to its name.
	createTrade: { type: Function, default: null },
	label: { type: String, default: "" },
	placeholder: { type: String, default: "" },
	error: { type: String, default: "" },
	disabled: { type: Boolean, default: false },
	dataTest: { type: String, default: "" },
});

const emit = defineEmits(["update:modelValue", "created"]);

const open = ref(false);
const query = ref("");
const root = ref(null);
onClickOutside(root, () => (open.value = false));

const selectedLabel = computed(() => {
	const s = props.suppliers.find((x) => x.name === props.modelValue);
	return s ? s.supplier_name || s.name : props.modelValue;
});

const matches = computed(() => {
	const term = query.value.trim().toLowerCase();
	return props.suppliers.filter((s) => {
		if (props.trade && !(s.trades || []).includes(props.trade)) return false;
		if (!term) return true;
		const haystack = [s.supplier_name, s.name, ...(s.trades || [])].join(" ").toLowerCase();
		return haystack.includes(term);
	});
});

function pick(name) {
	emit("update:modelValue", name);
	open.value = false;
	query.value = "";
}

// ---- "+ Create" dialog -------------------------------------------------------------------
const createOpen = ref(false);
const createName = ref("");
const createTrades = ref([]);
const newTradeName = ref("");
const createError = ref("");
const saving = ref(false);

function startCreate() {
	createName.value = query.value.trim();
	createTrades.value = props.trade ? [props.trade] : [];
	newTradeName.value = "";
	createError.value = "";
	createOpen.value = true;
	open.value = false;
}

function toggleTrade(t) {
	createTrades.value = createTrades.value.includes(t)
		? createTrades.value.filter((x) => x !== t)
		: [...createTrades.value, t];
}

async function addNewTrade() {
	const name = newTradeName.value.trim();
	if (!name || !props.createTrade) return;
	try {
		const created = await props.createTrade(name);
		if (!createTrades.value.includes(created))
			createTrades.value = [...createTrades.value, created];
		newTradeName.value = "";
	} catch (err) {
		createError.value = err.message || __("Could not add the trade.");
	}
}

async function saveSupplier() {
	const name = createName.value.trim();
	if (!name) {
		createError.value = __("Supplier name is required.");
		return;
	}
	saving.value = true;
	createError.value = "";
	try {
		const res = await addSupplier({ name, trades: createTrades.value });
		createOpen.value = false;
		emit("created", res.name);
		emit("update:modelValue", res.name);
	} catch (err) {
		createError.value = err.message || __("Could not create the supplier.");
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<div ref="root" class="relative min-w-0">
		<button
			type="button"
			:data-test="dataTest || undefined"
			class="flex h-7 w-full items-center justify-between gap-2 border bg-white px-2 text-start text-sm text-ink-700 transition-colors hover:bg-ink-50"
			style="border-radius: 6px"
			:class="error ? 'border-danger-500 ring-2 ring-danger-100' : 'border-ink-200'"
			:disabled="disabled"
			@click="open = !open"
		>
			<span class="min-w-0 flex-1 truncate" :class="modelValue ? '' : 'text-ink-400'">
				{{ selectedLabel || placeholder || __("— Select supplier —") }}
			</span>
			<span class="text-[10px] text-ink-400">▾</span>
		</button>

		<div
			v-if="open"
			class="absolute left-0 right-0 z-[80] mt-1 border border-ink-200 bg-white shadow-lg"
			style="border-radius: 6px"
			data-test="supplier-picker-panel"
		>
			<div class="border-b border-ink-100 p-2">
				<input
					v-model="query"
					type="text"
					class="h-7 w-full border border-ink-200 px-2 text-sm"
					style="border-radius: 4px"
					:placeholder="__('Search by name or trade')"
					data-test="supplier-picker-search"
					autofocus
				/>
			</div>
			<ul class="max-h-64 overflow-auto py-1" data-test="supplier-picker-list">
				<li v-for="s in matches" :key="s.name">
					<button
						type="button"
						class="block w-full px-3 py-1.5 text-start hover:bg-ink-50"
						:data-test="`supplier-picker-option-${s.name}`"
						@click="pick(s.name)"
					>
						<div class="truncate text-sm text-ink-800">
							{{ s.supplier_name || s.name }}
						</div>
						<div class="truncate text-[11px] text-ink-500">
							{{
								(s.trades || []).length
									? s.trades.join(" · ")
									: __("No trades yet")
							}}
						</div>
					</button>
				</li>
				<li v-if="!matches.length" class="px-3 py-2 text-xs text-ink-500">
					{{ __("No supplier matches.") }}
				</li>
			</ul>
			<button
				type="button"
				class="flex w-full items-center gap-1.5 border-t border-ink-100 px-3 py-2 text-start text-xs font-medium text-brand-700 hover:bg-brand-50"
				data-test="supplier-picker-create"
				@click="startCreate"
			>
				+
				{{ query.trim() ? __("Create “{0}”", [query.trim()]) : __("Create supplier") }}
			</button>
		</div>

		<Teleport to="body">
			<div
				v-if="createOpen"
				class="fixed inset-0 z-[90] flex items-center justify-center bg-black/30 p-4"
				data-test="supplier-create-dialog"
				@click.self="createOpen = false"
			>
				<div class="w-full max-w-md bg-white p-4 shadow-xl" style="border-radius: 8px">
					<h3 class="mb-3 text-sm font-semibold text-ink-900">
						{{ __("New supplier") }}
					</h3>
					<label class="mb-1 block text-[11px] font-medium text-ink-700">{{
						__("Name")
					}}</label>
					<input
						v-model="createName"
						type="text"
						class="mb-3 h-7 w-full border border-ink-200 px-2 text-sm"
						style="border-radius: 4px"
						data-test="supplier-create-name"
					/>
					<div class="mb-1 text-[11px] font-medium text-ink-700">{{ __("Trades") }}</div>
					<div
						class="mb-2 max-h-40 overflow-auto border border-ink-100 p-1"
						style="border-radius: 4px"
					>
						<label
							v-for="t in allTrades"
							:key="t"
							class="flex items-center gap-2 px-2 py-1 text-sm text-ink-700 hover:bg-ink-50"
						>
							<input
								type="checkbox"
								:checked="createTrades.includes(t)"
								:data-test="`supplier-create-trade-${t}`"
								@change="toggleTrade(t)"
							/>
							{{ t }}
						</label>
						<p v-if="!allTrades.length" class="px-2 py-1 text-xs text-ink-500">
							{{ __("No trades yet. Add one below.") }}
						</p>
					</div>
					<div v-if="createTrade" class="mb-3 flex gap-2">
						<input
							v-model="newTradeName"
							type="text"
							:placeholder="__('New trade, e.g. Glass')"
							class="h-7 min-w-0 flex-1 border border-ink-200 px-2 text-sm"
							style="border-radius: 4px"
							data-test="supplier-create-new-trade"
						/>
						<button
							type="button"
							class="h-7 border border-ink-200 px-2 text-xs text-ink-700 hover:bg-ink-50"
							style="border-radius: 4px"
							data-test="supplier-create-add-trade"
							@click="addNewTrade"
						>
							{{ __("+ Add trade") }}
						</button>
					</div>
					<p
						v-if="createError"
						class="mb-2 text-xs text-danger-600"
						data-test="supplier-create-error"
					>
						{{ createError }}
					</p>
					<div class="flex justify-end gap-2">
						<button
							type="button"
							class="h-7 border border-ink-200 px-3 text-xs text-ink-700 hover:bg-ink-50"
							style="border-radius: 4px"
							@click="createOpen = false"
						>
							{{ __("Cancel") }}
						</button>
						<button
							type="button"
							class="h-7 bg-brand-600 px-3 text-xs font-medium text-white hover:bg-brand-700 disabled:opacity-60"
							style="border-radius: 4px"
							:disabled="saving"
							data-test="supplier-create-save"
							@click="saveSupplier"
						>
							{{ __("Create supplier") }}
						</button>
					</div>
				</div>
			</div>
		</Teleport>
	</div>
</template>

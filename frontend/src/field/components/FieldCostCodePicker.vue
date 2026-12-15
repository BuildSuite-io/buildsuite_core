<script setup>
// The cost code on a phone (prototype SiteCostCodePicker, S493). The same field and value as the
// full app's CostCodePicker: the project's approved BOQ, a group or one of its items,
//   { type: 'group' | 'item', group_code, item_code, label } | null
// read from the same source (api.subcontract.get_project_cost_codes). The surface differs: a
// full-width field that opens a bottom sheet with search, groups as rows, items one tap below.
import { computed, ref, watch } from "vue";
import FieldSheet from "./FieldSheet.vue";
import { getProjectCostCodes } from "@/data/subcontractApi";
import { __ } from "@/utils/translate";

const props = defineProps({
	modelValue: { type: [Object, String], default: null },
	projectId: { type: String, required: true },
	placeholder: { type: String, default: "" },
	compact: { type: Boolean, default: false }, // inside a line card
});
const emit = defineEmits(["update:modelValue"]);

const open = ref(false);
const search = ref("");
const openGroup = ref(null);
const codes = ref(null); // null until loaded
const loadError = ref("");

async function load() {
	if (!props.projectId) return;
	loadError.value = "";
	try {
		codes.value = (await getProjectCostCodes(props.projectId)) || [];
	} catch (err) {
		codes.value = [];
		loadError.value = err.message;
	}
}
watch(
	() => props.projectId,
	() => {
		codes.value = null;
	}
);
watch(open, (v) => {
	if (v && codes.value === null) load();
});

// The flat list back into groups and their items.
const groups = computed(() => {
	const list = codes.value || [];
	const byCode = new Map();
	for (const c of list) {
		if (c.type === "Group") {
			byCode.set(c.group_code, {
				code: c.group_code,
				name: c.label.replace(`${c.group_code} · `, ""),
				label: c.label,
				items: [],
			});
		}
	}
	for (const c of list) {
		if (c.type !== "Item") continue;
		const g = byCode.get(c.group_code);
		if (g)
			g.items.push({
				code: c.item_code,
				description: c.label.replace(`${c.item_code} · `, ""),
				label: c.label,
			});
	}
	return [...byCode.values()];
});

const term = computed(() => search.value.trim().toLowerCase());
const has = (...xs) =>
	xs.some((x) =>
		String(x || "")
			.toLowerCase()
			.includes(term.value)
	);
const rows = computed(() =>
	groups.value
		.map((g) => {
			if (!term.value) return { g, items: g.items, match: true };
			const gMatch = has(g.code, g.name);
			const items = gMatch ? g.items : g.items.filter((i) => has(i.code, i.description));
			return { g, items, match: gMatch || items.length > 0 };
		})
		.filter((r) => r.match)
);
const isOpen = (g) => !!term.value || openGroup.value === g.code;

function pickGroup(g) {
	emit("update:modelValue", {
		type: "group",
		group_code: g.code,
		item_code: null,
		label: g.label,
	});
	close();
}
function pickItem(g, it) {
	emit("update:modelValue", {
		type: "item",
		group_code: g.code,
		item_code: it.code,
		label: it.label,
	});
	close();
}
function clear() {
	emit("update:modelValue", null);
	close();
}
function close() {
	open.value = false;
	search.value = "";
	openGroup.value = null;
}

const label = computed(() => {
	const v = props.modelValue;
	if (!v) return "";
	return typeof v === "string" ? v : v.label || v.group_code || "";
});
</script>

<template>
	<div>
		<button
			type="button"
			class="w-full flex items-center gap-2 border border-ink-200 rounded-xl px-3 text-start bg-white active:bg-ink-50"
			:class="compact ? 'min-h-[44px] text-sm' : 'min-h-[48px] text-base'"
			data-field-cost-code
			@click="open = true"
		>
			<span v-if="label" class="flex-1 min-w-0 truncate text-ink-900">{{ label }}</span>
			<span v-else class="flex-1 min-w-0 truncate text-ink-400">{{
				placeholder || __("No cost code")
			}}</span>
			<svg
				width="16"
				height="16"
				viewBox="0 0 24 24"
				fill="none"
				stroke="currentColor"
				stroke-width="2"
				class="text-ink-400 flex-shrink-0"
				aria-hidden="true"
			>
				<path d="m6 9 6 6 6-6" />
			</svg>
		</button>

		<FieldSheet
			v-if="open"
			:title="__('Cost code')"
			:sub="__('A group covers most cases. Open a group to code to one item.')"
			tall
			@close="close"
		>
			<div class="px-4 pt-3 pb-2 sticky top-0 bg-white">
				<input
					v-model="search"
					type="search"
					:placeholder="__('Search code or work, e.g. slab')"
					class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
				/>
			</div>
			<p v-if="codes === null" class="px-4 py-10 text-center text-sm text-ink-500">
				{{ __("Loading…") }}
			</p>
			<p v-else-if="loadError" class="px-4 py-10 text-center text-sm text-danger-700">
				{{ loadError }}
			</p>
			<p v-else-if="!groups.length" class="px-4 py-10 text-center text-sm text-ink-500">
				{{
					__(
						"This project has no approved estimate yet, so there are no cost codes to pick."
					)
				}}
			</p>
			<p v-else-if="!rows.length" class="px-4 py-10 text-center text-sm text-ink-500">
				{{ __("No cost code matches.") }}
			</p>
			<ul v-else class="pb-4">
				<li v-for="r in rows" :key="r.g.code" class="border-b border-ink-100">
					<div class="flex items-stretch">
						<button
							type="button"
							class="flex-1 min-w-0 text-start px-4 py-3 min-h-[52px] active:bg-brand-50"
							@click="pickGroup(r.g)"
						>
							<span class="block text-sm font-mono text-info-700">{{
								r.g.code
							}}</span>
							<span class="block text-base text-ink-900 truncate">{{
								r.g.name
							}}</span>
						</button>
						<button
							v-if="r.items.length && !term"
							type="button"
							class="w-14 flex items-center justify-center text-ink-500 active:bg-ink-50 border-s border-ink-100"
							:aria-label="
								isOpen(r.g)
									? __('Close {0}', [r.g.name])
									: __('Items in {0}', [r.g.name])
							"
							@click="openGroup = isOpen(r.g) ? null : r.g.code"
						>
							<svg
								width="18"
								height="18"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="2.5"
								:class="isOpen(r.g) ? 'rotate-90 rtl:-rotate-90' : ''"
								class="transition-transform rtl:-scale-x-100"
								aria-hidden="true"
							>
								<path d="m9 18 6-6-6-6" />
							</svg>
						</button>
					</div>
					<ul v-if="isOpen(r.g)" class="bg-ink-50">
						<li v-for="it in r.items" :key="it.code" class="border-t border-ink-100">
							<button
								type="button"
								class="w-full text-start ps-8 pe-4 py-2.5 min-h-[48px] active:bg-brand-50"
								@click="pickItem(r.g, it)"
							>
								<span class="block text-sm font-mono text-brand-700">{{
									it.code
								}}</span>
								<span class="block text-sm text-ink-700">{{
									it.description
								}}</span>
							</button>
						</li>
					</ul>
				</li>
			</ul>
			<template v-if="modelValue" #footer>
				<button
					type="button"
					class="w-full h-12 rounded-xl border border-ink-200 text-base text-danger-700 active:bg-ink-50"
					@click="clear"
				>
					{{ __("Clear cost code") }}
				</button>
			</template>
		</FieldSheet>
	</div>
</template>

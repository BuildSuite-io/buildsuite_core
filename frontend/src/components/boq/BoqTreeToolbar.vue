<script setup>
// Toolbar above the BOQ tree: expand / collapse all, the tree search and its match count, the
// compare note, the read-only note and "+ Add Group". Installed apps add their own buttons beside
// "+ Add Group" through the "boq.detail.toolbar" slot ({ boq, isEditable }).
import { computed } from "vue";
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import { usePermissions } from "@/composables/usePermissions";
import { __ } from "@/utils/translate";

const props = defineProps({
	boq: { type: Object, required: true },
	baseBoq: { type: Object, default: null },
	search: { type: String, default: "" },
	searching: { type: Boolean, default: false },
	filterState: { type: Object, default: null },
	compareMode: { type: Boolean, default: false },
	isEditable: { type: Boolean, default: false },
});
const emit = defineEmits(["update:search", "expand-all", "collapse-all", "add-group", "revision"]);
const { canEdit, canCreate } = usePermissions();

const searchModel = computed({
	get: () => props.search,
	set: (v) => emit("update:search", v),
});
</script>

<template>
	<!-- Toolbar above the tree -->
	<div class="flex items-center gap-2 mb-1.5">
		<button type="button" @click="emit('expand-all')" class="desk-link text-xs">
			{{ __("Expand all") }}
		</button>
		<span class="text-ink-300 text-xs">·</span>
		<button type="button" @click="emit('collapse-all')" class="desk-link text-xs">
			{{ __("Collapse all") }}
		</button>
		<!-- Tree search — filters to matching paths + auto-expands -->
		<div class="relative ms-2">
			<svg
				class="absolute start-2 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-ink-400 pointer-events-none"
				viewBox="0 0 24 24"
				fill="none"
				stroke="currentColor"
				stroke-width="2"
				stroke-linecap="round"
				stroke-linejoin="round"
			>
				<circle cx="11" cy="11" r="8" />
				<path d="m21 21-4.3-4.3" />
			</svg>
			<input
				v-model="searchModel"
				type="text"
				:aria-label="__('Search BOQ tree by code or description')"
				:placeholder="__('Search code / description…')"
				class="desk-input !py-1 !text-xs"
				style="width: 240px; padding-inline-start: 26px; padding-inline-end: 22px"
			/>
			<button
				v-if="searchModel"
				type="button"
				class="absolute end-1.5 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-700 text-sm leading-none"
				@click="searchModel = ''"
			>
				×
			</button>
		</div>
		<span
			v-if="searching"
			class="text-[11px] tabular-nums"
			:class="filterState?.matchCount ? 'text-ink-500' : 'text-danger-600'"
		>
			{{
				filterState?.matchCount
					? filterState.matchCount === 1
						? __("{0} match", [filterState.matchCount])
						: __("{0} matches", [filterState.matchCount])
					: __("No matches")
			}}
		</span>
		<div v-if="compareMode && baseBoq" class="ms-2 text-[11px] text-ink-500">
			{{ __("Δ vs R{0} shown on each item row", [baseBoq.revision]) }}
		</div>
		<div class="ms-auto flex items-center gap-2">
			<span
				v-if="!isEditable && boq.status === 'Draft'"
				class="text-[11px] text-ink-400 italic"
				>{{ __("Read-only") }}</span
			>
			<span v-else-if="!isEditable" class="text-[11px] text-ink-400 italic">
				{{ __("{0} — read-only · use", [__(boq.status)]) }}
				<button
					v-if="canCreate('boq') && canCreate('boqItem')"
					type="button"
					@click="emit('revision')"
					data-test="boq-readonly-revision"
					class="desk-link"
				>
					+ {{ __("Revision") }}
				</button>
				{{ __("to make changes") }}
			</span>
			<ExtensionSlot name="boq.detail.toolbar" :context="{ boq, isEditable }" />
			<button
				v-if="isEditable && canEdit('boq')"
				type="button"
				class="desk-save-btn"
				@click="emit('add-group')"
			>
				+ {{ __("Add Group") }}
			</button>
		</div>
	</div>
</template>

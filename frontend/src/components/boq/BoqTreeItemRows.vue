<script setup>
// One BOQ item in the tree: its row (Committed / Actual drill-downs, variance, WP, task, cost head),
// and when open its sub-items (the rate analysis) and the "+ Add sub-item" row. Rendered once per
// item inside BoqTree's grid, so it has no wrapper element. Installed apps add their own buttons to
// the row's hover actions through the "boq.item.actions" slot ({ item, boq, isEditable }); those
// show on read-only BOQs too.
import { computed } from "vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import { usePermissions } from "@/composables/usePermissions";
import { BOQ_TREE_GRID_STYLE, pctOf, variancePill } from "@/composables/useBoqTree";
import { fmtINR, fmtCompactINR, LATN, numberLocale } from "@/utils/format";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { slotsFor } from "@/sdk/registry";
import { __ } from "@/utils/translate";

const props = defineProps({
	item: { type: Object, required: true },
	boq: { type: Object, default: null },
	tree: { type: Object, required: true },
	costs: { type: Object, required: true },
	compareMode: { type: Boolean, default: false },
	baseAmount: { type: Function, required: true },
	wpMap: { type: Object, default: () => ({}) },
	isEditable: { type: Boolean, default: false },
	// Off when the site turned assembly explosion off (Project Settings).
	canExplode: { type: Boolean, default: true },
});
const emit = defineEmits([
	"explode",
	"edit-item",
	"delete-item",
	"add-sub-item",
	"edit-sub-item",
	"delete-sub-item",
]);
const { canEdit } = usePermissions();
const canEditRow = computed(() => props.isEditable && canEdit("boq"));
const hasExtensionActions = computed(() => slotsFor("boq.item.actions").length > 0);

// See BoqTree: the composables' objects never change identity.
const { searching, filterState, itemExpanded, visibleSubsFor, boqSubItemsByItem, toggleItem } =
	props.tree;
const { itemCommitted, itemActual, openItemCommitted, openItemActuals } = props.costs;

function wpCode(id) {
	return id ? props.wpMap[id]?.code || id : "";
}
function wpName(id) {
	return id ? props.wpMap[id]?.name || "" : "";
}
</script>

<template>
	<div
		class="relative group/row grid items-center border-b border-ink-100 hover:bg-brand-50 cursor-pointer"
		:class="{
			'bg-warning-50': searching && filterState?.mItems.has(item.id),
		}"
		:style="BOQ_TREE_GRID_STYLE"
		@click="toggleItem(item.id)"
	>
		<!-- Edit / Delete (hover-visible, only when BOQ is Draft) and extension actions -->
		<div
			v-if="canEditRow || hasExtensionActions"
			data-test="boq-item-actions"
			class="absolute end-1 top-1/2 -translate-y-1/2 opacity-0 group-hover/row:opacity-100 transition-opacity flex bg-white border border-ink-200 shadow-fp-sm z-10"
			style="border-radius: 2px"
		>
			<div class="contents" @click.stop>
				<ExtensionSlot name="boq.item.actions" :context="{ item, boq, isEditable }" />
			</div>
			<template v-if="canEditRow">
				<button
					v-if="item.assemblyId && canExplode"
					type="button"
					@click.stop="emit('explode', item)"
					class="px-1.5 py-0.5 text-xs text-brand-700 hover:bg-brand-50"
					:title="__('Explode from assembly into sub-items')"
				>
					⚡
				</button>
				<button
					type="button"
					@click.stop="emit('edit-item', item)"
					class="px-1.5 py-0.5 text-xs hover:bg-ink-50"
					:title="__('Edit item')"
				>
					<svg
						class="w-3.5 h-3.5"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('pencil')"
					/>
				</button>
				<button
					type="button"
					@click.stop="emit('delete-item', item)"
					class="px-1.5 py-0.5 text-xs text-danger-700 hover:bg-danger-50"
					:title="__('Delete item')"
				>
					<svg
						class="w-3.5 h-3.5"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('trash')"
					/>
				</button>
			</template>
		</div>
		<!-- One step in from the group (16px): the chevron and the code. On every
		     item; one with no sub-items shows a plain chevron and opens to
		     "+ Add sub-item". -->
		<div class="flex items-center ps-[22px]">
			<button
				type="button"
				class="boq-toggle"
				:class="{
					'boq-toggle-open': itemExpanded(item),
					'boq-toggle-empty': !boqSubItemsByItem(item.id).length,
				}"
				:aria-expanded="itemExpanded(item)"
				:aria-label="
					itemExpanded(item)
						? __('Hide the rate analysis of {0}', [item.code])
						: __('Show the rate analysis of {0}', [item.code])
				"
				:title="
					itemExpanded(item)
						? __('Hide the sub-items')
						: boqSubItemsByItem(item.id).length
						? __('Show the sub-items')
						: __('No sub-items yet')
				"
				data-test="boq-item-toggle"
				@click.stop="toggleItem(item.id)"
			>
				<svg
					class="rtl:-scale-x-100"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="2.25"
					stroke-linecap="round"
					stroke-linejoin="round"
					aria-hidden="true"
				>
					<path d="m9 18 6-6-6-6" />
				</svg>
			</button>
		</div>
		<div class="ps-7 pe-3 py-1.5 font-mono text-xs text-ink-700">
			{{ item.code }}
		</div>
		<div class="px-3 py-1.5 text-sm text-ink-800 min-w-0 break-words">
			{{ item.description }}
			<!-- LEFT AS-IS per prompt (Phase-5 prelude): Δ chip uses brand-tinted danger/success styling -->
			<span
				v-if="
					compareMode &&
					baseAmount(item.code) !== null &&
					baseAmount(item.code) !== item.plannedAmount
				"
				class="ms-2 text-[10px] px-1 py-0.5 rounded font-medium"
				:class="
					item.plannedAmount > baseAmount(item.code)
						? 'bg-danger-50 text-danger-700'
						: 'bg-success-50 text-success-700'
				"
				>Δ {{ item.plannedAmount > baseAmount(item.code) ? "+" : ""
				}}{{ fmtCompactINR(item.plannedAmount - baseAmount(item.code)) }}</span
			>
		</div>
		<div class="px-3 py-1.5 text-xs text-ink-600">{{ item.unit }}</div>
		<div class="px-3 py-1.5 text-end tabular-nums text-sm text-ink-700">
			{{ item.plannedQty.toLocaleString(numberLocale("INR"), LATN) }}
		</div>
		<div class="px-3 py-1.5 text-end tabular-nums text-sm text-ink-700">
			{{ item.rate.toLocaleString(numberLocale("INR"), LATN) }}
		</div>
		<div class="px-3 py-1.5 text-end tabular-nums text-sm text-ink-900">
			{{ fmtCompactINR(item.plannedAmount) }}
		</div>
		<div
			class="px-3 py-1.5 text-end tabular-nums text-sm text-info-700"
			data-test="boq-item-committed"
			:data-code="item.code"
			:data-amount="itemCommitted(item)"
		>
			<button
				v-if="itemCommitted(item)"
				type="button"
				class="tabular-nums text-info-700 hover:underline decoration-dotted"
				:title="__('Committed for {0} — click to see the orders', [item.code])"
				@click.stop="openItemCommitted(item)"
			>
				{{ fmtCompactINR(itemCommitted(item)) }}
			</button>
		</div>
		<div class="px-3 py-1.5">
			<div class="flex flex-col items-end">
				<button
					v-if="itemActual(item)"
					type="button"
					class="tabular-nums text-sm text-ink-700 hover:text-brand-700 hover:underline decoration-dotted"
					:title="`Actual for ${item.code} — click to see the source documents`"
					@click.stop="openItemActuals(item)"
				>
					{{ fmtCompactINR(itemActual(item)) }}
				</button>
				<span v-else class="tabular-nums text-sm text-ink-300">—</span>
				<div class="w-full h-1 bg-ink-100 overflow-hidden mt-1" style="border-radius: 2px">
					<div
						class="h-full"
						:class="
							itemActual(item) > item.plannedAmount
								? 'bg-danger-500'
								: itemActual(item) > item.plannedAmount * 0.9
								? 'bg-warning-500'
								: 'bg-success-500'
						"
						:style="`width: ${Math.min(
							100,
							pctOf(itemActual(item), item.plannedAmount)
						).toFixed(1)}%`"
					></div>
				</div>
			</div>
		</div>
		<div
			class="px-3 py-1.5 text-end tabular-nums text-sm"
			:class="
				variancePill(
					((itemActual(item) - item.plannedAmount) / (item.plannedAmount || 1)) * 100,
					itemActual(item)
				)
			"
		>
			{{
				item.plannedAmount
					? (
							((itemActual(item) - item.plannedAmount) / item.plannedAmount) *
							100
					  ).toFixed(1)
					: "0.0"
			}}%
		</div>
		<div class="px-3 py-1.5">
			<DeskLink
				v-if="item.workPackageId"
				:to="`/work-packages/${item.workPackageId}`"
				@click.stop
				class="text-[10px] font-mono"
				:title="wpName(item.workPackageId)"
				>{{ wpCode(item.workPackageId) }}</DeskLink
			>
			<span v-else class="text-[10px] text-ink-300">—</span>
		</div>
		<div class="px-3 py-1.5 text-center">
			<DeskLink
				v-if="item.taskId"
				:to="`/tasks/${item.taskId}`"
				@click.stop
				class="text-[10px] font-mono"
				>{{ item.taskId.slice(-4) }}</DeskLink
			>
			<span v-else class="text-[10px] text-ink-300">—</span>
		</div>
		<div class="px-3 py-1.5">
			<span
				v-if="item.costHead"
				class="text-[10px] px-1.5 py-0.5 bg-ink-100 text-ink-700"
				style="border-radius: 9999px"
				>{{ item.costHead }}</span
			>
			<span v-else class="text-[10px] text-ink-300">—</span>
		</div>
	</div>

	<!-- Sub-items: rate analysis. Indented, smaller, Rate Master links Desk-blue. -->
	<template v-if="itemExpanded(item)">
		<div
			v-for="si in visibleSubsFor(item)"
			:key="si.id"
			class="relative group/row grid items-center border-b border-ink-50"
			:class="searching && filterState?.mSubs.has(si.id) ? 'bg-warning-50' : 'bg-ink-50/40'"
			:style="BOQ_TREE_GRID_STYLE"
		>
			<div></div>
			<div></div>
			<div class="pe-3 py-1 text-xs text-ink-600 ps-10 min-w-0 break-words">
				↳ {{ si.description }}
				<DeskLink
					v-if="si.rateMasterId"
					:to="`/rate-master/${si.rateMasterId}`"
					@click.stop
					class="ms-2 text-[10px] font-mono"
					>{{ si.rateMasterId }}</DeskLink
				>
			</div>
			<div class="px-3 py-1 text-xs text-ink-500">
				{{ si.uom || item.unit }}
			</div>
			<div class="px-3 py-1 text-end tabular-nums text-xs text-ink-500">
				{{ si.qtyPerUnit }}
			</div>
			<div class="px-3 py-1 text-end tabular-nums text-xs text-ink-500">
				{{ si.rate.toLocaleString(numberLocale("INR"), LATN) }}
			</div>
			<div class="px-3 py-1 text-end tabular-nums text-xs text-ink-700">
				{{ fmtINR(si.amount) }}
			</div>
			<div></div>
			<div class="px-3 py-1 text-end text-[10px] text-ink-400">
				{{ __("per") }} {{ item.unit }}
			</div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>

			<!-- Edit / Delete (hover-visible) -->
			<div
				v-if="isEditable && canEdit('boq')"
				class="absolute end-1 top-1/2 -translate-y-1/2 opacity-0 group-hover/row:opacity-100 transition-opacity flex bg-white border border-ink-200 shadow-fp-sm z-10"
				style="border-radius: 2px"
			>
				<button
					type="button"
					@click.stop="emit('edit-sub-item', si, item)"
					class="px-1.5 py-0.5 text-xs hover:bg-ink-50"
					:title="__('Edit sub-item')"
				>
					<svg
						class="w-3.5 h-3.5"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('pencil')"
					/>
				</button>
				<button
					type="button"
					@click.stop="emit('delete-sub-item', si)"
					class="px-1.5 py-0.5 text-xs text-danger-700 hover:bg-danger-50"
					:title="__('Delete sub-item')"
				>
					<svg
						class="w-3.5 h-3.5"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('trash')"
					/>
				</button>
			</div>
		</div>
		<div
			v-if="!boqSubItemsByItem(item.id).length"
			class="grid items-center border-b border-ink-50 bg-ink-50/40 text-[11px] text-ink-400 italic"
			:style="BOQ_TREE_GRID_STYLE"
		>
			<div></div>
			<div></div>
			<div class="pe-3 py-1 ps-10">
				{{ __("No rate analysis recorded for this item.") }}
			</div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
		</div>

		<!-- Inline "+ Add Sub-item" affordance (hidden while searching) -->
		<div
			v-if="isEditable && !searching && canEdit('boq')"
			class="grid items-center border-b border-dashed border-ink-200 bg-ink-50/40 cursor-pointer hover:bg-brand-50"
			:style="BOQ_TREE_GRID_STYLE"
			@click="emit('add-sub-item', item)"
		>
			<div></div>
			<div></div>
			<div class="pe-3 py-1 ps-10 text-[11px] text-brand-700 font-medium">
				+ {{ __("Add sub-item to {0}", [item.code]) }}
			</div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
			<div></div>
		</div>
	</template>
</template>

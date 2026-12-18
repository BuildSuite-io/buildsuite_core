<script setup>
// The BOQ's 3-level tree (Group → Item → Sub-item), Desk styling: the header strip, the group rows
// with their Committed / Actual drill-downs, each group's items (BoqTreeItemRows), the "+ Add item"
// rows, the uncoded-material note and the empty state. `tree` is the page's useBoqTree() and
// `costs` its useBoqCosts(); edits are raised as events for the page to run.
import { RouterLink } from "vue-router";
import { usePermissions } from "@/composables/usePermissions";
import { BOQ_TREE_GRID_STYLE, variancePill } from "@/composables/useBoqTree";
import BoqTreeItemRows from "@/components/boq/BoqTreeItemRows.vue";
import { fmtCompactINR, currencySymbol } from "@/utils/format";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { __ } from "@/utils/translate";

const props = defineProps({
	boq: { type: Object, default: null },
	tree: { type: Object, required: true },
	costs: { type: Object, required: true },
	hasGroups: { type: Boolean, default: false },
	hasProject: { type: Boolean, default: false },
	isEditable: { type: Boolean, default: false },
	compareMode: { type: Boolean, default: false },
	baseAmount: { type: Function, required: true },
	wpMap: { type: Object, default: () => ({}) },
	canExplode: { type: Boolean, default: true },
});
const emit = defineEmits([
	"add-group",
	"edit-group",
	"delete-group",
	"add-item",
	"explode",
	"edit-item",
	"delete-item",
	"add-sub-item",
	"edit-sub-item",
	"delete-sub-item",
]);
const { canEdit } = usePermissions();

// The composables' objects never change identity, so their refs are taken once here and
// unwrapped by the template like any top-level binding.
const {
	searching,
	filterState,
	visibleGroupsList,
	visibleItemsFor,
	groupExpanded,
	groupTotals,
	toggleGroup,
} = props.tree;
const {
	uncodedCommitted,
	groupCommitted,
	groupActual,
	groupCoverage,
	openGroupCommitted,
	openGroupActuals,
} = props.costs;
</script>

<template>
	<!-- The 3-level tree — Desk styling. overflow-x-auto so the row grid keeps
	     its full min-width on narrow viewports. -->
	<div class="bg-white border border-ink-200 overflow-x-auto" style="border-radius: 2px">
		<!-- Header strip -->
		<div
			class="grid items-center bg-ink-50 border-b border-ink-200 text-[11px] text-ink-500 uppercase tracking-wider font-semibold"
			:style="BOQ_TREE_GRID_STYLE"
		>
			<div></div>
			<div class="px-3 py-2">{{ __("Code") }}</div>
			<div class="px-3 py-2">{{ __("Description") }}</div>
			<div class="px-3 py-2">{{ __("Unit") }}</div>
			<div class="px-3 py-2 text-end">{{ __("Plan Qty") }}</div>
			<div class="px-3 py-2 text-end">{{ __("Rate") }} ({{ currencySymbol() }})</div>
			<div class="px-3 py-2 text-end">{{ __("Planned") }}</div>
			<div class="px-3 py-2 text-end">{{ __("Committed") }}</div>
			<div class="px-3 py-2 text-end">{{ __("Actual") }}</div>
			<div class="px-3 py-2 text-end">{{ __("Variance") }}</div>
			<div class="px-3 py-2">{{ __("WP") }}</div>
			<div class="px-3 py-2 text-center">{{ __("Task") }}</div>
			<div class="px-3 py-2">{{ __("Cost Head") }}</div>
		</div>

		<template v-for="g in visibleGroupsList" :key="g.id">
			<!-- Group row — bold, light grey, slightly larger -->
			<div
				class="relative group/row grid items-center border-b border-ink-200 hover:bg-ink-100 cursor-pointer"
				:class="
					searching && filterState?.mGroups.has(g.id) ? 'bg-warning-50' : 'bg-ink-50'
				"
				:style="BOQ_TREE_GRID_STYLE"
				@click="toggleGroup(g.id)"
			>
				<div class="flex items-center ps-1.5">
					<button
						type="button"
						class="boq-toggle"
						:class="{ 'boq-toggle-open': groupExpanded(g) }"
						:aria-expanded="groupExpanded(g)"
						:aria-label="
							groupExpanded(g)
								? __('Collapse {0} {1}', [g.code, g.name])
								: __('Expand {0} {1}', [g.code, g.name])
						"
						:title="groupExpanded(g) ? __('Hide the items') : __('Show the items')"
						data-test="boq-group-toggle"
						:data-code="g.code"
						@click.stop="toggleGroup(g.id)"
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
				<div class="px-3 py-2 font-mono text-xs text-ink-700">{{ g.code }}</div>
				<div class="px-3 py-2 text-sm font-semibold text-ink-900">
					{{ g.name }}
				</div>
				<div></div>
				<div></div>
				<div class="px-3 py-2 text-end text-[11px] text-ink-500">
					{{ groupTotals(g.id).count }} {{ __("items") }}
				</div>
				<div class="px-3 py-2 text-end tabular-nums text-sm font-medium text-ink-900">
					{{ fmtCompactINR(groupTotals(g.id).planned) }}
				</div>
				<div
					class="px-3 py-2 text-end tabular-nums text-sm text-info-700"
					data-test="boq-group-committed"
					:data-code="g.code"
					:data-amount="groupCommitted(g)"
				>
					<button
						v-if="groupCommitted(g)"
						type="button"
						class="tabular-nums text-info-700 hover:underline decoration-dotted"
						:title="__('Committed for {0} — click to see the orders', [g.code])"
						@click.stop="openGroupCommitted(g)"
					>
						{{ fmtCompactINR(groupCommitted(g)) }}
					</button>
					<span v-else>{{ fmtCompactINR(groupCommitted(g)) }}</span>
				</div>
				<div class="px-3 py-2 text-end text-sm text-ink-700">
					<span v-if="groupActual(g)" class="relative inline-block group/cov">
						<button
							type="button"
							class="tabular-nums text-ink-700 hover:text-brand-700 hover:underline decoration-dotted"
							:title="
								__('Actual for {0} — click to see the source documents', [g.code])
							"
							@click.stop="openGroupActuals(g)"
						>
							{{ fmtCompactINR(groupActual(g)) }}
						</button>
						<!-- Coverage shown on hover only, so it doesn't grow the row height. -->
						<span
							v-if="groupCoverage(g) && groupCoverage(g).groupCoded > 0.5"
							class="pointer-events-none absolute end-0 bottom-full mb-1 hidden group-hover/cov:block z-30 whitespace-nowrap bg-ink-900 text-white text-[10px] px-2 py-1 rounded shadow-lg"
						>
							{{
								__("{0} of {1} at item level", [
									fmtCompactINR(groupCoverage(g).itemCoded),
									fmtCompactINR(groupCoverage(g).actual),
								])
							}}
						</span>
					</span>
					<span v-else class="text-ink-300">—</span>
				</div>
				<div
					class="px-3 py-2 text-end text-sm tabular-nums font-medium"
					:class="
						variancePill(
							((groupActual(g) - groupTotals(g.id).planned) /
								(groupTotals(g.id).planned || 1)) *
								100,
							groupActual(g)
						)
					"
				>
					{{
						groupTotals(g.id).planned
							? (
									((groupActual(g) - groupTotals(g.id).planned) /
										groupTotals(g.id).planned) *
									100
							  ).toFixed(1)
							: "0.0"
					}}%
				</div>
				<div></div>
				<div></div>
				<div></div>

				<!-- Edit / Delete (hover-visible, only when BOQ is Draft) -->
				<div
					v-if="isEditable && canEdit('boq')"
					class="absolute end-1 top-1/2 -translate-y-1/2 opacity-0 group-hover/row:opacity-100 transition-opacity flex bg-white border border-ink-200 shadow-fp-sm"
					style="border-radius: 2px"
				>
					<button
						type="button"
						@click.stop="emit('edit-group', g)"
						class="px-1.5 py-0.5 text-xs hover:bg-ink-50"
						:title="__('Edit group')"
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
						@click.stop="emit('delete-group', g)"
						class="px-1.5 py-0.5 text-xs text-danger-700 hover:bg-danger-50"
						:title="__('Delete group')"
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

			<!-- Items inside group -->
			<template v-if="groupExpanded(g)">
				<BoqTreeItemRows
					v-for="item in visibleItemsFor(g)"
					:key="item.id"
					:item="item"
					:boq="boq"
					:tree="tree"
					:costs="costs"
					:compare-mode="compareMode"
					:base-amount="baseAmount"
					:wp-map="wpMap"
					:is-editable="isEditable"
					:can-explode="canExplode"
					@explode="emit('explode', $event)"
					@edit-item="emit('edit-item', $event)"
					@delete-item="emit('delete-item', $event)"
					@add-sub-item="emit('add-sub-item', $event)"
					@edit-sub-item="(si, it) => emit('edit-sub-item', si, it)"
					@delete-sub-item="emit('delete-sub-item', $event)"
				/>

				<!-- Inline "+ Add Item" affordance — at the bottom of the expanded group (hidden while searching) -->
				<div
					v-if="isEditable && !searching && canEdit('boq')"
					class="grid items-center border-b border-dashed border-ink-200 cursor-pointer hover:bg-brand-50"
					:style="BOQ_TREE_GRID_STYLE"
					@click="emit('add-item', g.id)"
				>
					<div></div>
					<div></div>
					<div class="px-3 py-1.5 text-xs text-brand-700 font-medium">
						+ {{ __("Add item to {0} — {1}", [g.code, g.name]) }}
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

		<!-- Material ordered against no BOQ group: stated, since it is not in Committed above. -->
		<div
			v-if="hasProject && uncodedCommitted > 0"
			class="px-4 py-2 border-t border-ink-200 bg-warning-50 text-[11px] text-ink-700"
			data-test="boq-uncoded-po"
		>
			{{
				__(
					"{0} of material has been ordered on this project without a cost code, so it is not in Committed above.",
					[fmtCompactINR(uncodedCommitted)]
				)
			}}
			<RouterLink to="/procurement/purchase-orders" class="desk-link">{{
				__("Open purchase orders")
			}}</RouterLink>
		</div>

		<div v-if="!hasGroups" class="px-4 py-12 text-center text-sm text-ink-400">
			{{ __("This BOQ has no groups yet.") }}
			<button
				v-if="isEditable && canEdit('boq')"
				type="button"
				class="desk-link ms-1"
				@click="emit('add-group')"
			>
				+ {{ __("Add the first group") }}
			</button>
		</div>
	</div>
</template>

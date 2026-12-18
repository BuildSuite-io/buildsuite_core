<script setup>
// The project page's Scope Changes tab: the Scope Change Orders raised against the project.
import { useRouter, RouterLink } from "vue-router";
import StatusBadge from "@/components/StatusBadge.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DocTypeListView from "@/components/doctype/DocTypeListView.vue";
import { usePermissions } from "@/composables/usePermissions";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

defineProps({
	resolvedProjectId: { type: String, default: "" },
	scoBaseFilters: { type: Array, default: () => [] },
});
const emit = defineEmits(["count-change"]);

const router = useRouter();
const { canCreate } = usePermissions();
</script>

<template>
	<div class="pt-4">
		<DocTypeListView
			doctype="Scope Change Order"
			:field-order="['title', 'type', 'impact', 'recoverable', 'status', 'raised_date']"
			:columns="[
				{ key: 'name', label: __('ID') },
				{ key: 'title', label: __('Title') },
				{ key: 'type', label: __('Type') },
				{ key: 'impact', label: __('Impact'), align: 'right' },
				{ key: 'status', label: __('Status') },
				{ key: 'raised_date', label: __('Date') },
			]"
			:base-filters="scoBaseFilters"
			:search-fields="['title', 'name']"
			cache-key="buildsuite-sco-project-tab"
			row-key="name"
			initial-order-by="creation desc"
			:search-placeholder="__('Search scope changes…')"
			:compact="true"
			@row-click="(row) => router.push('/sco/' + row.name)"
			@count-change="emit('count-change', $event)"
		>
			<template #actions>
				<RouterLink
					v-if="canCreate('sco')"
					:to="`/sco/new?project=${resolvedProjectId}`"
					class="desk-save-btn"
					>{{ __("+ Raise SCO") }}</RouterLink
				>
			</template>
			<template #cell-name="{ row }">
				<DeskLink :to="`/sco/${row.name}`" class="font-mono text-xs" @click.stop>{{
					row.name
				}}</DeskLink>
			</template>
			<template #cell-title="{ row }">
				<span class="text-ink-900">{{ row.title }}</span>
			</template>
			<template #cell-impact="{ row }">
				<span
					class="tabular-nums"
					:class="Number(row.impact) >= 0 ? 'text-danger-700' : 'text-success-700'"
				>
					{{ Number(row.impact) >= 0 ? "+" : "-"
					}}{{ fmtINR(Math.abs(Number(row.impact) || 0)) }}
				</span>
			</template>
			<template #cell-status="{ row }">
				<StatusBadge :status="row.status" />
			</template>
			<template #empty>
				<div class="text-sm text-ink-500">
					{{ __("No scope changes on this project.") }}
				</div>
			</template>
		</DocTypeListView>
	</div>
</template>

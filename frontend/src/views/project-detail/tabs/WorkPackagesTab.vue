<script setup>
// The project page's Work Packages tab: the project's work packages, filterable by project.
import { useRouter, RouterLink } from "vue-router";
import StatusBadge from "@/components/StatusBadge.vue";
import DeskList from "@/components/desk/DeskList.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import { usePermissions } from "@/composables/usePermissions";
import { fmtCompactINR, fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";
import { WP_COLS } from "@/views/project-detail/projectDetailConfig";

defineProps({
	project: { type: Object, required: true },
	workPackages: { type: Array, default: () => [] },
	wpFiltered: { type: Array, default: () => [] },
	wpProgress: { type: Number, default: 0 },
	wpProjectFilterOptions: { type: Array, default: () => [] },
});
const wpSearch = defineModel("wpSearch", { type: String, default: "" });
const wpProjectFilter = defineModel("wpProjectFilter", { type: String, default: "" });

const router = useRouter();
const { canCreate } = usePermissions();
const wpCols = WP_COLS;

function onWpRowClick(row) {
	router.push(`/work-packages/${row.id}`);
}
</script>

<template>
	<div class="pt-4">
		<div class="flex items-center gap-2 mb-2">
			<span class="text-xs text-ink-500">
				{{ workPackages.length }}
				{{ workPackages.length === 1 ? __("package") : __("packages") }} ·
				{{ __("avg progress") }}
				<span class="text-ink-900 font-medium">{{ wpProgress }}%</span>
			</span>
			<RouterLink
				v-if="canCreate('workPackage')"
				:to="{ name: 'wp-new', query: { projectId: project.id } }"
				class="desk-save-btn ms-auto"
				>{{ __("+ Add Work Package") }}</RouterLink
			>
		</div>
		<DeskList
			v-model="wpSearch"
			:rows="wpFiltered"
			:columns="wpCols"
			row-key="id"
			ext-doctype="Work Package"
			:search-placeholder="__('Search work packages…')"
			@row-click="onWpRowClick"
		>
			<template #filter-chips>
				<DeskSelect v-model="wpProjectFilter" class="!w-52">
					<option value="">{{ __("Project: Any") }}</option>
					<option v-for="p in wpProjectFilterOptions" :key="p.id" :value="p.id">
						{{ p.name }}
					</option>
				</DeskSelect>
			</template>
			<template #cell-code="{ row }">
				<DeskLink :to="`/work-packages/${row.id}`" @click.stop class="font-mono text-xs">{{
					row.code
				}}</DeskLink>
			</template>
			<template #cell-name="{ row }">
				<span class="text-ink-900 font-medium">{{ row.name }}</span>
			</template>
			<template #cell-status="{ row }">
				<StatusBadge :status="row.status" />
			</template>
			<template #cell-budget="{ row }">
				<span class="tabular-nums">{{ fmtCompactINR(row.budget) }}</span>
			</template>
			<template #cell-progress="{ row }">
				<div class="flex items-center justify-end gap-2">
					<div class="w-14 h-1.5 bg-ink-100 overflow-hidden" style="border-radius: 2px">
						<div class="h-full bg-success-500" :style="`width:${row.progress}%`"></div>
					</div>
					<span class="text-xs tabular-nums w-8 text-end">{{ row.progress }}%</span>
				</div>
			</template>
			<template #cell-timeline="{ row }">
				<span class="text-xs text-ink-500 whitespace-nowrap"
					>{{ fmtDate(row.startDate) }} <span class="bidi-arrow">→</span>
					{{ fmtDate(row.endDate) }}</span
				>
			</template>
			<template #empty>
				<div class="text-sm text-ink-500">{{ __("No work packages yet.") }}</div>
			</template>
		</DeskList>
	</div>
</template>

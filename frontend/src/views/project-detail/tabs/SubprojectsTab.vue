<script setup>
// The project page's Subprojects tab: the child projects, with + New Subproject.
import { useRouter } from "vue-router";
import StatusBadge from "@/components/StatusBadge.vue";
import UserAvatar from "@/components/UserAvatar.vue";
import DeskList from "@/components/desk/DeskList.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import { usePermissions } from "@/composables/usePermissions";
import { fmtCompactINR } from "@/utils/format";
import { __ } from "@/utils/translate";
import { SUB_COLS } from "@/views/project-detail/projectDetailConfig";

defineProps({
	subs: { type: Array, default: () => [] },
	subsFiltered: { type: Array, default: () => [] },
	progressBarColor: { type: Function, required: true },
});
const emit = defineEmits(["add"]);
const subSearch = defineModel("subSearch", { type: String, default: "" });

const router = useRouter();
const { canCreate } = usePermissions();
const subCols = SUB_COLS;

function onSubRowClick(row) {
	router.push(`/projects/${row.id}`);
}
</script>

<template>
	<div class="pt-4">
		<div class="flex items-center gap-2 mb-2">
			<span class="text-xs text-ink-500">
				<span class="text-ink-900 font-medium"
					>{{ subs.length }}
					{{ subs.length === 1 ? __("subproject") : __("subprojects") }}</span
				>
			</span>
			<button
				v-if="canCreate('project')"
				type="button"
				class="desk-save-btn ms-auto"
				@click="emit('add')"
			>
				{{ __("+ New Subproject") }}
			</button>
		</div>
		<DeskList
			v-model="subSearch"
			:rows="subsFiltered"
			:columns="subCols"
			row-key="id"
			ext-doctype="Project"
			:search-placeholder="__('Search subprojects…')"
			@row-click="onSubRowClick"
		>
			<template #cell-code="{ row }">
				<DeskLink :to="`/projects/${row.id}`" @click.stop class="font-mono text-xs">{{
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
						<div
							class="h-full"
							:class="progressBarColor(row)"
							:style="`width:${row.progress}%`"
						></div>
					</div>
					<span class="text-xs tabular-nums w-8 text-end">{{ row.progress }}%</span>
				</div>
			</template>
			<template #cell-pm="{ row }">
				<UserAvatar :user-id="row.pm" size="xs" />
			</template>
			<template #empty>
				<div class="text-sm text-ink-500">
					{{ __("No subprojects yet ·") }}
					<DeskLink @click="emit('add')">{{ __("Create the first one →") }}</DeskLink>
				</div>
			</template>
		</DeskList>
	</div>
</template>

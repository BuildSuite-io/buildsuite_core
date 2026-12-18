<script setup>
// The project page's BOQ tab: the project's BOQ revisions and the active (approved) one.
import { useRouter, RouterLink } from "vue-router";
import StatusBadge from "@/components/StatusBadge.vue";
import DeskList from "@/components/desk/DeskList.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import { fmtCompactINR, fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";
import { BOQ_COLS } from "@/views/project-detail/projectDetailConfig";

defineProps({
	boqs: { type: Array, default: () => [] },
	boqsFiltered: { type: Array, default: () => [] },
	activeBoq: { type: Object, default: null },
});
const boqSearch = defineModel("boqSearch", { type: String, default: "" });

const router = useRouter();
const boqCols = BOQ_COLS;

function onBoqRowClick(row) {
	router.push(`/boq/${row.id}`);
}
</script>

<template>
	<div class="pt-4">
		<div class="flex items-center gap-2 mb-2">
			<span class="text-xs text-ink-500">
				{{ boqs.length }}
				{{ boqs.length === 1 ? __("BOQ revision") : __("BOQ revisions") }}
				<template v-if="activeBoq">
					· {{ __("active:") }}
					<DeskLink :to="`/boq/${activeBoq.id}`" class="font-mono">{{
						activeBoq.id
					}}</DeskLink>
					({{ fmtCompactINR(activeBoq.totals.planned) }} {{ __("planned") }} ·
					{{ fmtCompactINR(activeBoq.totals.actual) }} {{ __("actual") }})
				</template>
			</span>
			<RouterLink
				to="/boq"
				class="text-xs text-ink-600 hover:text-ink-900 px-2 py-1 border border-ink-200 bg-white ms-auto"
				style="border-radius: 2px"
				>{{ __("Open BOQ module →") }}</RouterLink
			>
		</div>
		<DeskList
			v-model="boqSearch"
			:rows="boqsFiltered"
			:columns="boqCols"
			row-key="id"
			ext-doctype="BOQ"
			:search-placeholder="__('Search BOQ revisions…')"
			@row-click="onBoqRowClick"
		>
			<template #cell-id="{ row }">
				<DeskLink :to="`/boq/${row.id}`" @click.stop class="font-mono text-xs">{{
					row.id
				}}</DeskLink>
			</template>
			<template #cell-title="{ row }">
				<span class="text-ink-900 text-xs">{{ row.title }}</span>
			</template>
			<template #cell-revision="{ row }">
				<span class="font-mono text-xs">R{{ row.revision }}</span>
			</template>
			<template #cell-status="{ row }">
				<StatusBadge :status="row.status" />
			</template>
			<template #cell-sourceScoId="{ row }">
				<span class="text-xs font-mono text-ink-500">{{ row.sourceScoId || "—" }}</span>
			</template>
			<template #cell-planned="{ row }">
				<span class="tabular-nums">{{ fmtCompactINR(row.totals.planned) }}</span>
			</template>
			<template #cell-actual="{ row }">
				<span class="tabular-nums text-ink-700">{{
					fmtCompactINR(row.totals.actual)
				}}</span>
			</template>
			<template #cell-preparedDate="{ row }">
				<span class="text-xs text-ink-500">{{ fmtDate(row.preparedDate) }}</span>
			</template>
			<template #empty>
				<div class="text-sm text-ink-500">
					{{ __("No BOQ on this project ·") }}
					<RouterLink to="/boq" class="desk-link">{{
						__("Create one in the BOQ module →")
					}}</RouterLink>
				</div>
			</template>
		</DeskList>
	</div>
</template>

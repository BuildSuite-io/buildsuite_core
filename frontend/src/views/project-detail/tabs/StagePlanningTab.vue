<script setup>
// The project page's Stage Planning tab: the project's stages, and on an empty project the seed
// from the category template (PTT-005). Always mounted (the page shows it with v-show) so its
// count reaches the tab badge before the tab is opened; reload() refreshes the list.
import { ref } from "vue";
import { useRouter, RouterLink } from "vue-router";
import StatusBadge from "@/components/StatusBadge.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DocTypeListView from "@/components/doctype/DocTypeListView.vue";
import { useConfirm } from "@/composables/useConfirm";
import { usePermissions } from "@/composables/usePermissions";
import { showToast } from "@/utils/appToast";
import { serverErrorMessage } from "@/utils/frappeError";
import { fmtDate } from "@/utils/format";
import { __, flowArrow } from "@/utils/translate";

const props = defineProps({
	project: { type: Object, required: true },
	resolvedProjectId: { type: String, default: "" },
	stageBaseFilters: { type: Array, default: () => [] },
	templateSummary: { type: Object, default: null },
});
const emit = defineEmits(["count-change"]);

const router = useRouter();
const confirmDialog = useConfirm();
const { canCreate, canEdit } = usePermissions();
const stageListRef = ref(null);
defineExpose({ reload: () => stageListRef.value?.reload() });

async function seedFromTemplate() {
	if (!props.templateSummary) return;
	const n = props.templateSummary.stage_count;
	const ok = await confirmDialog({
		title: __("Seed default stages"),
		message: __(
			"Seed {0} default stages from the {1} template?\n\nThis creates {0} stages on top of any existing ones — it does not replace or merge.",
			[n, props.project.type]
		),
		confirmLabel: __("Seed stages"),
	});
	if (!ok) return;
	try {
		const body = new URLSearchParams({ project: props.resolvedProjectId });
		const res = await fetch(
			"/api/method/buildsuite_core.utils.project.seed_stages_from_template",
			{
				method: "POST",
				credentials: "include",
				headers: {
					"Content-Type": "application/x-www-form-urlencoded",
					"X-Frappe-CSRF-Token": window.csrf_token || "",
				},
				body: body.toString(),
			}
		);
		const data = await res.json().catch(() => ({}));
		// The server's own message (e.g. no template for the category), not the exception class.
		if (!res.ok)
			throw new Error(
				serverErrorMessage(data?._server_messages) ||
					data?.exception ||
					data?.exc_type ||
					`HTTP ${res.status}`
			);
		showToast(__("Seeded {0} stages", [data?.message?.seeded ?? n]));
		stageListRef.value?.reload();
	} catch (err) {
		showToast(err.message || __("Failed to seed stages"), "error");
	}
}

// Visual-only stage status derivation. Same logic as StagePlanningsView; kept
// inline here to avoid an extra import for one helper. NO Stage Review aggregation.
// Today's LOCAL date (toISOString is the UTC date: a day behind after local midnight east of UTC).
const NOW = new Date();
const TODAY_STR = [
	NOW.getFullYear(),
	String(NOW.getMonth() + 1).padStart(2, "0"),
	String(NOW.getDate()).padStart(2, "0"),
].join("-");
function stageStatus(s) {
	if (!s.planned_start && !s.planned_end) return "Not Started";
	if (s.planned_start && TODAY_STR < s.planned_start) return "Not Started";
	if (s.planned_end && TODAY_STR > s.planned_end) return "Complete";
	return "In Progress";
}
function stageStatusClass(s) {
	if (s === "Complete") return "bg-success-50 text-success-700";
	if (s === "In Progress") return "bg-info-50 text-info-700";
	return "bg-ink-100 text-ink-600";
}
</script>

<template>
	<div class="pt-4">
		<DocTypeListView
			ref="stageListRef"
			doctype="Stage Planning"
			:field-order="[
				'stage_name',
				'description',
				'planned_start',
				'planned_end',
				'task_count',
				'completed_task_count',
				'planned_task_count',
				'workflow_state',
			]"
			:columns="[
				{
					key: 'stage_name',
					label: __('Stage'),
					fields: ['stage_name', 'description'],
				},
				{ key: 'planned_start', label: __('Start') },
				{ key: 'planned_end', label: __('End') },
				{
					key: 'planned_task_count',
					label: __('Tasks'),
					fields: ['completed_task_count', 'task_count'],
				},
				{
					key: '_status',
					label: __('Status'),
					fields: ['planned_start', 'planned_end', 'workflow_state'],
				},
				{ key: '_open', label: '', fields: ['name'], align: 'right' },
			]"
			:base-filters="stageBaseFilters"
			:search-fields="['stage_name', 'name']"
			cache-key="buildsuite-stage-planning-project-tab-v2"
			row-key="name"
			initial-order-by="planned_start asc"
			:search-placeholder="__('Search stages…')"
			:compact="true"
			@row-click="(row) => router.push('/stage-plannings/' + row.name)"
			@count-change="emit('count-change', $event)"
		>
			<template #actions>
				<RouterLink
					v-if="canCreate('stagePlanning')"
					:to="{ name: 'stage-planning-new', query: { projectId: project.id } }"
					class="desk-save-btn"
					>{{ __("+ Add Stage") }}</RouterLink
				>
			</template>

			<template #cell-stage_name="{ row }">
				<span class="text-ink-900 font-medium">{{ row.stage_name }}</span>
				<div v-if="row.description" class="text-[11px] text-ink-500 truncate mt-0.5">
					{{ row.description }}
				</div>
			</template>
			<template #cell-planned_start="{ row }">
				<span class="text-xs text-ink-700">{{ fmtDate(row.planned_start) || "—" }}</span>
			</template>
			<template #cell-planned_end="{ row }">
				<span class="text-xs text-ink-700">{{ fmtDate(row.planned_end) || "—" }}</span>
			</template>
			<template #cell-planned_task_count="{ row }">
				<span
					class="text-xs text-ink-700 tabular-nums"
					:title="__('Completed tasks / total tasks in stage')"
					>{{ row.completed_task_count || 0 }} / {{ row.task_count || 0 }}</span
				>
			</template>
			<template #cell-_status="{ row }">
				<span class="inline-flex items-center gap-1">
					<span
						class="text-[10px] px-1.5 py-0.5 font-medium"
						style="border-radius: 2px"
						:class="stageStatusClass(stageStatus(row))"
						>{{ __(stageStatus(row)) }}</span
					>
					<StatusBadge
						v-if="row.workflow_state"
						:status="row.workflow_state"
						size="xs"
					/>
				</span>
			</template>
			<template #cell-_open="{ row }">
				<DeskLink :to="`/stage-plannings/${row.name}`" @click.stop class="text-xs">{{
					__("Open →")
				}}</DeskLink>
			</template>

			<template #empty>
				<div class="py-4">
					<div class="text-sm text-ink-500 italic mb-3">
						{{ __("No stages planned yet.") }}
					</div>
					<!-- The seed writes to the project (the server checks Project write): offer it only to
					     whoever may edit the project; anyone else plans stages by hand. -->
					<div
						v-if="templateSummary && canEdit('project')"
						class="flex items-center gap-2 flex-wrap"
					>
						<button
							v-if="canCreate('stagePlanning')"
							type="button"
							class="desk-save-btn"
							@click="seedFromTemplate"
						>
							{{ __("+ Seed from {0} template", [project.type]) }}
						</button>
						<RouterLink
							v-if="canCreate('stagePlanning')"
							:to="{
								name: 'stage-planning-new',
								query: { projectId: project.id },
							}"
							class="desk-link text-xs"
						>
							{{ __("or plan one manually →") }}
						</RouterLink>
						<div class="basis-full text-[11px] text-ink-500 mt-1">
							{{ __("Will seed {0} stages —", [templateSummary.stage_count]) }}
							{{ templateSummary.stage_names.join(` ${flowArrow()} `) }}.
						</div>
					</div>
					<div v-else class="flex items-center gap-2 flex-wrap">
						<RouterLink
							v-if="canCreate('stagePlanning')"
							:to="{
								name: 'stage-planning-new',
								query: { projectId: project.id },
							}"
							class="desk-save-btn"
						>
							{{ __("+ Plan first stage") }}
						</RouterLink>
						<div
							v-if="!templateSummary"
							class="basis-full text-[11px] text-ink-500 mt-1 italic"
						>
							{{
								__(
									'No template configured for project type "{0}" — plan stages manually.',
									[project.type]
								)
							}}
						</div>
					</div>
				</div>
			</template>
		</DocTypeListView>
	</div>
</template>

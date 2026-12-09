<script setup>
// One project in the Field app (prototype SiteProjectHomeView, S231/S471/S493): the site jobs as
// tiles with live counts (api.field.get_project). The tiles ARE the navigation.
//   Subcontractors shows only for someone who records headcounts, on a project with a
//   subcontractor work order.
import { computed, ref, watch } from "vue";
import FieldActionTile from "../components/FieldActionTile.vue";
import { rememberProject } from "../useProjectName";
import { getFieldProject } from "@/data/fieldApi";

const props = defineProps({ projectId: { type: String, required: true } });

const project = ref(null);
const error = ref("");

async function load() {
	error.value = "";
	try {
		project.value = await getFieldProject(props.projectId);
		rememberProject(project.value.name, project.value.project_name);
	} catch (err) {
		error.value = err.message;
	}
}
watch(() => props.projectId, load, { immediate: true });

const base = computed(() => `/p/${encodeURIComponent(props.projectId)}`);
const t = computed(() => project.value?.tiles || {});
const subs = computed(() => t.value.subcontractors);
</script>

<template>
	<div class="px-4 py-5">
		<p v-if="error" class="text-sm text-danger-700">{{ error }}</p>
		<p v-else-if="!project" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
		<div v-else class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
			<FieldActionTile
				:to="`${base}/tasks`"
				icon="check-circle"
				:label="__('My tasks')"
				:count="t.tasks || null"
			/>
			<FieldActionTile
				:to="`${base}/attendance`"
				icon="users-2"
				:label="__('Attendance')"
				:count="t.attendance_done ? '✓' : '!'"
				:count-tone="t.attendance_done ? 'ok' : 'warn'"
			/>
			<FieldActionTile
				v-if="subs && subs.total"
				:to="`${base}/subcontractors`"
				icon="hard-hat"
				:label="__('Subcontractors')"
				:count="subs.left ? subs.left : '✓'"
				:count-tone="subs.left ? 'warn' : 'ok'"
			/>
			<FieldActionTile
				:to="`${base}/request-material`"
				icon="clipboard-list"
				:label="__('Material requests')"
				:count="t.material_requests || null"
			/>
			<FieldActionTile
				:to="`${base}/deliveries`"
				icon="procurement"
				:label="__('Deliveries')"
				:count="t.deliveries || null"
				:count-tone="t.deliveries ? 'warn' : 'neutral'"
			/>
			<FieldActionTile
				:to="`${base}/consumption`"
				icon="stock"
				:label="__('Material consumption')"
				:count="t.stock_items || null"
			/>
			<FieldActionTile
				:to="`${base}/documents`"
				icon="file-text"
				:label="__('Documents')"
				:count="t.documents || null"
			/>
		</div>
	</div>
</template>

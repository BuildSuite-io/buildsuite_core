<script setup>
// /p/:projectId/:flow[/:recordId] — picks the project's flow screen by the route (prototype SiteFlowView). An
// unknown flow goes back to the project home.
import { computed, defineAsyncComponent, watch } from "vue";
import { useRouter } from "vue-router";

const props = defineProps({
	projectId: { type: String, required: true },
	flow: { type: String, required: true },
	recordId: { type: String, default: "" }, // /p/:projectId/:flow/:recordId opens one record
});
const router = useRouter();

const FLOWS = {
	tasks: defineAsyncComponent(() => import("../flows/FieldTasksFlow.vue")),
	attendance: defineAsyncComponent(() => import("../flows/FieldAttendanceFlow.vue")),
	"request-material": defineAsyncComponent(() =>
		import("../flows/FieldRequestMaterialFlow.vue")
	),
	deliveries: defineAsyncComponent(() => import("../flows/FieldDeliveriesFlow.vue")),
	consumption: defineAsyncComponent(() => import("../flows/FieldConsumptionFlow.vue")),
	documents: defineAsyncComponent(() => import("../flows/FieldDocumentsFlow.vue")),
	subcontractors: defineAsyncComponent(() => import("../flows/FieldSubconManpowerFlow.vue")),
};

const comp = computed(() => FLOWS[props.flow] || null);
watch(
	comp,
	(c) => {
		if (!c) router.replace(`/p/${encodeURIComponent(props.projectId)}`);
	},
	{ immediate: true }
);
</script>

<template>
	<component :is="comp" v-if="comp" :project-id="projectId" :record-id="recordId" />
</template>

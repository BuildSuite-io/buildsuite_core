<script setup>
// Raise the next claim. Short on purpose: the lines are filled in from progress and changed on the
// claim itself.
import { ref, watch } from "vue";
import { useRouter } from "vue-router";
import ClaimDialog from "@/components/client-bill/ClaimDialog.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import { activeCompanyFilter } from "@/composables/useActiveCompany";
import { createClientBill, newClaimDefaults } from "@/data/clientBillApi";
import { toDateInputValue } from "@/utils/dateInput";
import { __ } from "@/utils/translate";

const props = defineProps({
	label: { type: String, required: true },
	// Set on a project's page; empty lets the person pick.
	projectId: { type: String, default: "" },
});
const emit = defineEmits(["close"]);
const router = useRouter();
const companyFilter = activeCompanyFilter();

const project = ref(props.projectId);
const periodTo = ref(toDateInputValue(new Date()));
const retention = ref(5);
const blocker = ref("");
const checking = ref(false);
const saving = ref(false);
let asked = 0;
watch(
	project,
	async (id) => {
		blocker.value = "";
		if (!id) return;
		const no = ++asked;
		checking.value = true;
		try {
			const res = await newClaimDefaults(id);
			if (no !== asked) return;
			blocker.value = res.blocker || "";
			retention.value = res.retention_percent;
		} catch (err) {
			if (no === asked) blocker.value = err.message;
		} finally {
			if (no === asked) checking.value = false;
		}
	},
	{ immediate: true }
);
async function create() {
	saving.value = true;
	try {
		const { name } = await createClientBill({
			project: project.value,
			period_to: periodTo.value,
			retention_percent: Number(retention.value) || 0,
		});
		emit("close");
		router.push(`/client-bills/${name}`);
	} catch (err) {
		blocker.value = err.message;
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<ClaimDialog :title="__('New {0}', [__(label)])" @close="emit('close')">
		<div class="space-y-4">
			<DeskField
				v-if="!projectId"
				:label="__('Project')"
				required
				:hint="__('It needs an approved estimate.')"
			>
				<DeskLinkPicker
					v-model="project"
					doctype="Project"
					label-field="project_name"
					value-field="name"
					:search-fields="['project_name', 'custom_project_id', 'name']"
					:filters="companyFilter"
					:placeholder="__('Select a project')"
				/>
			</DeskField>
			<div class="grid grid-cols-2 gap-3">
				<DeskField :label="__('Work done up to')" required>
					<DeskInput v-model="periodTo" type="date" />
				</DeskField>
				<DeskField :label="__('Retention %')" :hint="__('Held back by the client.')">
					<DeskInput v-model="retention" type="number" :min="0" :max="100" step="any" />
				</DeskField>
			</div>
			<p
				v-if="blocker"
				class="bg-warning-50 border border-warning-200 px-3 py-2 text-xs text-ink-900 rounded-md"
				data-test="claim-blocker"
			>
				{{ blocker }}
			</p>
			<p v-else class="text-[11px] text-ink-500">
				{{
					__(
						"Quantities are filled in from certified measurement, or from task progress where nothing is measured. You can change them on the draft."
					)
				}}
			</p>
		</div>
		<template #action>
			<button
				type="button"
				class="desk-save-btn"
				data-test="claim-create"
				:disabled="!project || !periodTo || !!blocker || checking || saving"
				@click="create"
			>
				{{ saving ? __("Creating…") : __("Create draft") }}
			</button>
		</template>
	</ClaimDialog>
</template>

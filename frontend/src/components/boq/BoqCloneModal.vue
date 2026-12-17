<script setup>
// Clone the BOQ: to another project, or within this project from one work package to another.
import { ref } from "vue";
import { useRouter } from "vue-router";
import { usePermissions } from "@/composables/usePermissions";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import * as boqApi from "@/utils/boqApi";
import { showToast } from "@/utils/appToast";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

const props = defineProps({
	boq: { type: Object, required: true },
});
// reload: cloned into this same BOQ; the page reloads the tree.
const emit = defineEmits(["close", "reload"]);
const router = useRouter();
const { canCreate } = usePermissions();

const form = ref({ toProject: "", toWorkPackage: "", fromWorkPackage: "", title: "" });
async function doClone() {
	const f = form.value;
	const sameProject = !f.toProject || f.toProject === props.boq.projectId;
	const payload = sameProject
		? {
				from_project: props.boq.projectId,
				to_project: props.boq.projectId,
				from_work_package: f.fromWorkPackage,
				to_work_package: f.toWorkPackage,
		  }
		: {
				from_project: props.boq.projectId,
				to_project: f.toProject,
				to_work_package: f.toWorkPackage || null,
				title: f.title || null,
		  };
	try {
		const res = await boqApi.cloneBoq(payload);
		emit("close");
		if (res?.boq && res.boq !== props.boq.id) router.push(`/boq/${res.boq}`);
		else emit("reload");
		showToast(__("Cloned"));
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to clone"), "error");
	}
}
</script>

<template>
	<!-- ========== Clone modal ========== -->
	<div
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-4"
		@click="emit('close')"
	>
		<div
			class="bg-white border border-ink-200 shadow-fp-lg w-full max-w-md"
			style="border-radius: 2px"
			@click.stop
		>
			<div class="px-4 py-3 border-b border-ink-200 flex items-center">
				<h2 class="text-sm font-semibold text-ink-900">{{ __("Clone BOQ") }}</h2>
				<button
					type="button"
					@click="emit('close')"
					class="ms-auto text-ink-400 hover:text-ink-900"
				>
					✕
				</button>
			</div>
			<div class="p-4 space-y-3">
				<DeskField
					:label="__('To project')"
					:hint="__('Leave blank to clone within this project (WP → WP).')"
				>
					<DeskLinkPicker
						v-model="form.toProject"
						doctype="Project"
						label-field="project_name"
						value-field="name"
						:search-fields="['project_name', 'custom_project_id', 'name']"
						:placeholder="__('— Same project —')"
					/>
				</DeskField>
				<div
					v-if="!form.toProject || form.toProject === boq.projectId"
					class="grid grid-cols-2 gap-3"
				>
					<DeskField :label="__('From WP')" required>
						<DeskLinkPicker
							v-model="form.fromWorkPackage"
							doctype="Work Package"
							label-field="work_package_name"
							value-field="name"
							:search-fields="['work_package_name', 'code', 'name']"
							:filters="[['project', '=', boq.projectId]]"
							:placeholder="__('Source WP')"
						/>
					</DeskField>
					<DeskField :label="__('To WP')" required>
						<DeskLinkPicker
							v-model="form.toWorkPackage"
							doctype="Work Package"
							label-field="work_package_name"
							value-field="name"
							:search-fields="['work_package_name', 'code', 'name']"
							:filters="[['project', '=', boq.projectId]]"
							:placeholder="__('Target WP')"
						/>
					</DeskField>
				</div>
				<DeskField v-else :label="__('Title')">
					<DeskInput v-model="form.title" :placeholder="__('Cloned BOQ title')" />
				</DeskField>
			</div>
			<div class="px-4 py-2 border-t border-ink-200 flex items-center justify-end gap-2">
				<button
					type="button"
					@click="emit('close')"
					class="text-xs text-ink-600 hover:text-ink-900 px-2 py-1"
				>
					{{ __("Cancel") }}
				</button>
				<button
					v-if="canCreate('boq')"
					type="button"
					@click="doClone"
					class="desk-save-btn"
				>
					{{ __("Clone") }}
				</button>
			</div>
		</div>
	</div>
</template>

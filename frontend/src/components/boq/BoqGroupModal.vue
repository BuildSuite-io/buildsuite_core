<script setup>
// Add / edit a BOQ group. `modal` is { mode: "add" } or { mode: "edit", id, code, name }. Saves the
// group and tells the page, which closes it and reloads the tree.
import { ref } from "vue";
import { createDataAdapter } from "@/data/adapters";
import { useDataStore } from "@/stores";
import { usePermissions } from "@/composables/usePermissions";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import { showToast } from "@/utils/appToast";
import { parseFrappeError } from "@/utils/frappeError";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { __ } from "@/utils/translate";

const props = defineProps({
	modal: { type: Object, required: true },
	boqId: { type: String, required: true },
	groups: { type: Array, default: () => [] },
});
// saved(createdName): createdName is the new group's name on add, else null.
const emit = defineEmits(["close", "saved"]);
const adapter = createDataAdapter(useDataStore());
const { canEdit } = usePermissions();

const form = ref(
	props.modal.mode === "edit"
		? { code: props.modal.code, name: props.modal.name }
		: { code: "", name: "" }
);

// Code is optional. Blank → auto-generate: groups get the next unused letter (A, B, C …).
function nextGroupCode() {
	const used = new Set(props.groups.map((g) => (g.code || "").toUpperCase()));
	for (let i = 0; i < 26; i++) {
		const c = String.fromCharCode(65 + i);
		if (!used.has(c)) return c;
	}
	let n = used.size + 1;
	while (used.has("G" + n)) n++;
	return "G" + n;
}

async function saveGroup() {
	if (!form.value.name.trim()) {
		showToast(__("Name is required."), "error");
		return;
	}
	const code = form.value.code.trim() || nextGroupCode();
	const payload = { code, group_name: form.value.name.trim() };
	try {
		if (props.modal.mode === "add") {
			const created = await adapter.create("BOQ Group", { boq: props.boqId, ...payload });
			emit("saved", created?.name || null);
		} else {
			await adapter.update("BOQ Group", props.modal.id, payload);
			emit("saved", null);
		}
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to save group"), "error");
	}
}
</script>

<template>
	<!-- ========== Group modal (add + edit) ========== -->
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
				<h2 class="text-sm font-semibold text-ink-900">
					{{ modal.mode === "add" ? __("New group") : __("Edit group") }}
				</h2>
				<button
					type="button"
					@click="emit('close')"
					class="ms-auto text-ink-400 hover:text-ink-900"
					:aria-label="__('Close')"
				>
					<svg
						class="w-4 h-4"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('x')"
					/>
				</button>
			</div>
			<div class="p-4 space-y-3">
				<div class="grid grid-cols-3 gap-3">
					<DeskField
						:label="__('Code')"
						:hint="__('Leave blank to auto-generate (A, B, C…)')"
					>
						<DeskInput v-model="form.code" :placeholder="__('Auto')" />
					</DeskField>
					<div class="col-span-2">
						<DeskField :label="__('Name')" required>
							<DeskInput
								v-model="form.name"
								:placeholder="__('e.g. Civil Works — RCC')"
							/>
						</DeskField>
					</div>
				</div>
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
					v-if="canEdit('boq')"
					type="button"
					@click="saveGroup"
					class="desk-save-btn"
				>
					{{ modal.mode === "add" ? __("Create group") : __("Save changes") }}
				</button>
			</div>
		</div>
	</div>
</template>

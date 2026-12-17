<script setup>
// Create a new revision of the BOQ (mirrors the prototype's S134 modal — a styled dialog with an
// optional SCO reference + title, plus an inline duplicate-title check — instead of a
// window.prompt). Opens the new revision on success.
import { computed, ref } from "vue";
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
	// The project's BOQs (name, revision, title) — for the duplicate-title check.
	projectBoqs: { type: Array, default: () => [] },
});
const emit = defineEmits(["close"]);
const router = useRouter();
const { canCreate } = usePermissions();

const form = ref({ sourceSco: "", title: "" });
const titleConflict = computed(() => {
	const t = (form.value.title || "").trim().toLowerCase();
	if (!t) return false;
	return props.projectBoqs.some((b) => (b.title || "").trim().toLowerCase() === t);
});
async function submitRevision() {
	if (titleConflict.value) return;
	try {
		const name = await boqApi.createRevision(
			props.boq.id,
			form.value.sourceSco.trim() || null,
			form.value.title.trim() || null
		);
		emit("close");
		if (name) router.push(`/boq/${name}`);
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to create revision"), "error");
	}
}
</script>

<template>
	<!-- ========== Revision modal (S134 — styled, replaces window.prompt) ========== -->
	<div
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-6"
		@click.self="emit('close')"
	>
		<div
			class="bg-white border border-ink-200 w-full max-w-lg shadow-fp-lg flex flex-col"
			style="border-radius: 12px; max-height: calc(100vh - 3rem)"
			@click.stop
		>
			<header
				class="px-5 py-3 border-b border-ink-200 flex items-center justify-between"
				style="border-radius: 12px 12px 0 0"
			>
				<div>
					<h2 class="text-sm font-semibold text-ink-900">
						{{ __("Create new revision") }}
					</h2>
					<p class="text-[11px] text-ink-500 mt-0.5">
						{{
							__(
								"A new Draft revision is cloned from this one. Optionally reference a Scope Change Order."
							)
						}}
					</p>
				</div>
				<button
					type="button"
					class="text-ink-500 hover:text-ink-900 text-lg leading-none flex-shrink-0 ms-3"
					@click="emit('close')"
				>
					×
				</button>
			</header>
			<div class="p-5 overflow-y-auto flex-1 space-y-4">
				<DeskField
					:label="__('Linked SCO')"
					:hint="
						__('Optional reference to a Scope Change Order this revision addresses.')
					"
				>
					<DeskLinkPicker
						v-model="form.sourceSco"
						doctype="Scope Change Order"
						label-field="title"
						value-field="name"
						:search-fields="['title', 'name']"
						:filters="[['project', '=', boq.projectId]]"
						order-by="creation desc"
						:placeholder="__('Search this project\'s SCOs…')"
					/>
				</DeskField>
				<DeskField
					:label="__('Revision title')"
					:hint="titleConflict ? '' : __('Optional. Auto-generated if blank.')"
					:error="
						titleConflict
							? __(
									'A revision titled “{0}” already exists on this project. Pick a different title.',
									[form.title.trim()]
							  )
							: ''
					"
				>
					<DeskInput
						v-model="form.title"
						:placeholder="__('e.g. Façade scope upgrade — R3')"
					/>
				</DeskField>
			</div>
			<footer
				class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2"
				style="border-radius: 0 0 12px 12px"
			>
				<button
					type="button"
					class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
					style="border-radius: 6px"
					@click="emit('close')"
				>
					{{ __("Cancel") }}
				</button>
				<button
					v-if="canCreate('boq')"
					type="button"
					class="desk-save-btn"
					:disabled="titleConflict"
					@click="submitRevision"
				>
					{{ __("Create revision") }}
				</button>
			</footer>
		</div>
	</div>
</template>

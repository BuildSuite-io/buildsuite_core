<script setup>
// Import an Estimate Template onto a Draft BOQ, with a preview of what the picked template will
// seed (grouped rows, rates and total) before importing.
import { ref, watch } from "vue";
import { usePermissions } from "@/composables/usePermissions";
import DeskLink from "@/components/desk/DeskLink.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import * as boqApi from "@/utils/boqApi";
import { showToast } from "@/utils/appToast";
import { parseFrappeError } from "@/utils/frappeError";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	boqId: { type: String, required: true },
});
// imported: the page reloads the tree.
const emit = defineEmits(["close", "imported"]);
const { canEdit } = usePermissions();

const form = ref({ template: "" });
const preview = ref(null);
const previewLoading = ref(false);
watch(
	() => form.value.template,
	async (tpl) => {
		preview.value = null;
		if (!tpl) return;
		previewLoading.value = true;
		try {
			preview.value = await boqApi.estimateTemplatePreview(tpl);
		} catch (err) {
			showToast(
				parseFrappeError(err).summary ?? __("Could not load the template preview"),
				"error"
			);
		} finally {
			previewLoading.value = false;
		}
	}
);
async function doImport() {
	if (!form.value.template) return;
	try {
		await boqApi.importTemplate(props.boqId, form.value.template);
		emit("close");
		emit("imported");
		showToast(__("Template imported"));
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to import template"), "error");
	}
}
</script>

<template>
	<!-- ========== Import template modal ========== -->
	<div
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-6"
		@click.self="emit('close')"
	>
		<div
			class="bg-white border border-ink-200 w-full max-w-3xl shadow-fp-lg flex flex-col"
			style="border-radius: 12px; max-height: calc(100vh - 3rem)"
			@click.stop
		>
			<header
				class="px-5 py-3 border-b border-ink-200 flex items-center justify-between"
				style="border-radius: 12px 12px 0 0"
			>
				<div>
					<h2 class="text-sm font-semibold text-ink-900">
						{{ __("Import from Template") }}
					</h2>
					<p class="text-[11px] text-ink-500 mt-0.5">
						{{
							__(
								"Seeds skeleton rows onto this Draft BOQ. Existing lines stay intact. Assembly-driven lines auto-explode into snapshot sub-items."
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
				<DeskField :label="__('Template')" required>
					<DeskLinkPicker
						v-model="form.template"
						doctype="Estimate Template"
						label-field="template_name"
						value-field="name"
						:search-fields="['template_code', 'template_name', 'name']"
						:placeholder="__('Pick a template…')"
					/>
				</DeskField>

				<!-- Selected template description -->
				<div
					v-if="preview?.description"
					class="px-3 py-2 bg-ink-50 border border-ink-200 text-[11px] text-ink-700 italic"
					style="border-radius: 6px"
				>
					{{ preview.description }}
				</div>

				<div v-if="previewLoading" class="text-xs text-ink-500 py-4 text-center">
					{{ __("Loading preview…") }}
				</div>

				<!-- Preview block — header strip + per-row grid + footer total -->
				<div
					v-else-if="preview && preview.rows.length"
					class="border border-ink-200 overflow-hidden"
					style="border-radius: 8px"
				>
					<div
						class="px-3 py-2 bg-gradient-to-r from-brand-50 to-white border-b border-ink-200 flex items-center justify-between"
					>
						<div>
							<div
								class="text-[11px] uppercase tracking-wider text-ink-500 font-semibold"
							>
								{{ __("Preview · what gets created") }}
							</div>
							<div class="text-[11px] text-ink-500 mt-0.5">
								{{
									__("{0} line(s) · grouped by template's group names", [
										preview.rows.length,
									])
								}}
							</div>
						</div>
						<div class="text-end">
							<div
								class="text-[10px] uppercase tracking-wider text-ink-500 font-medium"
							>
								{{ __("Estimated total") }}
							</div>
							<div class="text-sm font-semibold text-ink-900 tabular-nums">
								{{ fmtINR(preview.total) }}
							</div>
						</div>
					</div>

					<div
						class="grid bg-ink-50 border-b border-ink-100 text-[10px] uppercase tracking-wider text-ink-500 font-medium"
						style="
							grid-template-columns:
								32px minmax(0, 1.4fr)
								60px 70px 90px 90px 90px;
						"
					>
						<div class="px-2 py-1.5">#</div>
						<div class="px-2 py-1.5">{{ __("Source") }}</div>
						<div class="px-2 py-1.5">{{ __("Unit") }}</div>
						<div class="px-2 py-1.5 text-end">{{ __("Qty") }}</div>
						<div class="px-2 py-1.5 text-end">{{ __("Rate") }}</div>
						<div class="px-2 py-1.5 text-end">{{ __("Amount") }}</div>
						<div class="px-2 py-1.5">{{ __("Cost head") }}</div>
					</div>

					<div class="divide-y divide-ink-100 text-xs">
						<div
							v-for="(row, i) in preview.rows"
							:key="i"
							class="grid items-center"
							style="
								grid-template-columns:
									32px minmax(0, 1.4fr)
									60px 70px 90px 90px 90px;
							"
						>
							<div class="px-2 py-2 text-ink-400 tabular-nums">
								{{ i + 1 }}
							</div>
							<div class="px-2 py-2 min-w-0">
								<div class="text-ink-900 font-medium truncate">
									{{ row.source_label || "—" }}
								</div>
								<div class="text-ink-500 text-[11px] truncate">
									<span
										v-if="row.source_kind"
										class="text-[9px] px-1 py-0.5 me-1 font-medium uppercase tracking-wider"
										:class="
											row.source_kind === 'Assembly'
												? 'bg-brand-50 text-brand-700'
												: 'bg-ink-100 text-ink-600'
										"
										style="border-radius: 2px"
										>{{ row.source_kind }}</span
									>
									{{ row.group_name || __("Auto from template") }}
								</div>
							</div>
							<div class="px-2 py-2 text-ink-700">{{ row.unit || "—" }}</div>
							<div class="px-2 py-2 text-end tabular-nums text-ink-700">
								{{ row.qty }}
							</div>
							<div class="px-2 py-2 text-end tabular-nums text-ink-700">
								{{ fmtINR(row.rate) }}
							</div>
							<div class="px-2 py-2 text-end tabular-nums font-medium text-ink-900">
								{{ fmtINR(row.amount) }}
							</div>
							<div class="px-2 py-2 text-ink-700">
								{{ row.cost_head || "—" }}
							</div>
						</div>
					</div>

					<div
						class="grid border-t border-ink-200 bg-ink-50 text-xs"
						style="
							grid-template-columns:
								32px minmax(0, 1.4fr)
								60px 70px 90px 90px 90px;
						"
					>
						<div
							class="px-2 py-2 text-end text-[11px] uppercase tracking-wider text-ink-500 font-medium"
							style="grid-column: 1 / span 5"
						>
							{{ __("Total of imported lines") }}
						</div>
						<div class="px-2 py-2 text-end tabular-nums font-semibold text-ink-900">
							{{ fmtINR(preview.total) }}
						</div>
						<div></div>
					</div>
				</div>

				<!-- Empty state -->
				<div
					v-else-if="preview"
					class="px-3 py-4 bg-ink-50 border border-ink-200 text-xs text-ink-500 italic"
					style="border-radius: 6px"
				>
					{{ __("No rows on the chosen template. Author rows on") }}
					<DeskLink to="/estimate-template" class="desk-link">{{
						__("Estimate Templates")
					}}</DeskLink>
					{{ __("or pick another template above.") }}
				</div>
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
					v-if="canEdit('boq')"
					type="button"
					class="desk-save-btn"
					:disabled="!preview || !preview.rows.length"
					@click="doImport"
				>
					{{ __("Import {0} row(s)", [preview?.rows?.length || 0]) }}
				</button>
			</footer>
		</div>
	</div>
</template>

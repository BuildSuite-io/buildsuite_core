<script setup>
// The Task page's "File progress entry" dialog. The page owns the form, its errors, the picked files
// and the save (useTaskProgressEntry); this dialog draws them and opens the file / camera pickers.
// Its <ExtensionFormScope> is exposed as `scope` so the save can run the Task Progress Entry hooks.
import { ref } from "vue";
import UserAvatar from "@/components/UserAvatar.vue";
import ExtensionFormScope from "@/components/ExtensionFormScope.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import ProgressDoneField from "@/components/task/ProgressDoneField.vue";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { __ } from "@/utils/translate";

defineProps({
	filingProgress: { type: Boolean, default: false },
	task: { type: Object, required: true },
	progressForm: { type: Object, required: true },
	progressErrors: { type: Object, default: () => ({}) },
	pendingAttachments: { type: Array, default: () => [] }, // [{ fileName, mime, size, url, file }]
	savingProgress: { type: Boolean, default: false },
	enteredByName: { type: String, default: "" },
	enteredByRole: { type: String, default: "" },
	measure: { type: Object, default: () => ({ byQty: false, uom: "%", total: 100 }) }, // taskMeasure(task)
	canEditOnTask: { type: Boolean, default: false }, // shows "Change unit or total on the task"
});
const emit = defineEmits([
	"cancel",
	"save",
	"clear-error",
	"files-picked",
	"remove-attachment",
	"edit-task",
]);

const WEATHER_OPTIONS = ["Clear", "Rainy", "Hot", "Cold", "Storm"];
const progressScope = ref(null);
defineExpose({ scope: progressScope });

const progressFileInput = ref(null);
// Second input wired with `accept="image/*" capture="environment"` so on
// mobile it opens the rear camera directly (web Capture API). On desktop the
// browser falls back to a file picker filtered to images.
const progressCameraInput = ref(null);

function fmtBytes(n) {
	if (!n) return "0 B";
	if (n < 1024) return `${n} B`;
	if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
	return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

function openProgressFilePicker() {
	if (progressFileInput.value) progressFileInput.value.click();
}
function openProgressCamera() {
	if (progressCameraInput.value) progressCameraInput.value.click();
}
function onProgressFilesPicked(ev) {
	emit("files-picked", ev);
}
function removePendingAttachment(idx) {
	emit("remove-attachment", idx);
}
function cancelProgressEntry() {
	emit("cancel");
}
function saveProgressEntry() {
	emit("save");
}
function clearProgressError(key) {
	emit("clear-error", key);
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="filingProgress"
			data-test="tpe-modal"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-6"
			@click.self="cancelProgressEntry"
		>
			<div
				class="bg-white border border-ink-200 w-full max-w-2xl shadow-fp-lg flex flex-col"
				style="border-radius: 12px; max-height: calc(100vh - 3rem)"
				@click.stop
			>
				<!-- Modal header (pinned) -->
				<header
					class="px-5 py-3 border-b border-ink-200 flex items-center justify-between flex-shrink-0 bg-white"
					style="border-radius: 12px 12px 0 0"
				>
					<div class="min-w-0 flex-1">
						<h2 class="text-sm font-semibold text-ink-900">
							{{ __("File progress entry") }}
						</h2>
						<p class="text-[11px] text-ink-500 mt-0.5 truncate">
							{{ task.name }} · {{ __("currently") }} {{ task.progress }}% ·
							{{ __(task.status) }}
						</p>
					</div>
					<button
						type="button"
						class="text-ink-500 hover:text-ink-900 text-lg leading-none flex-shrink-0 ms-3"
						:aria-label="__('Close')"
						@click="cancelProgressEntry"
					>
						×
					</button>
				</header>

				<!-- Modal body — the only scrolling region -->
				<div class="p-5 overflow-y-auto flex-1">
					<ExtensionFormScope
						ref="progressScope"
						doctype="Task Progress Entry"
						:form="progressForm"
					>
						<DeskSection id="progress" :title="__('Progress')" :cols="2">
							<ProgressDoneField
								v-model:pct="progressForm.progressPct"
								v-model:qty="progressForm.progressQty"
								:measure="measure"
								:min-pct="task.progress || 0"
								:can-edit-on-task="canEditOnTask"
								:errors="progressErrors"
								@input="
									clearProgressError('progressPct');
									clearProgressError('progressQty');
								"
								@edit-task="emit('edit-task')"
							/>
							<DeskField
								name="entry_date"
								:label="__('Entry date')"
								:error="progressErrors.entryDate"
							>
								<DeskInput
									v-model="progressForm.entryDate"
									type="date"
									@change="clearProgressError('entryDate')"
								/>
							</DeskField>
							<DeskField
								name="entered_by"
								:label="__('Entered by')"
								:hint="__('Stamped automatically from the signed-in user.')"
							>
								<div class="flex items-center gap-2 py-1">
									<UserAvatar :user-id="progressForm.enteredBy" size="xs" />
									<span class="text-sm text-ink-800">{{ enteredByName }}</span>
									<span v-if="enteredByRole" class="text-[11px] text-ink-500"
										>· {{ enteredByRole }}</span
									>
								</div>
							</DeskField>
							<div class="md:col-span-2">
								<DeskField
									name="narrative"
									:label="__('Narrative')"
									:hint="
										__(
											'What was completed today? Any context worth recording?'
										)
									"
								>
									<DeskTextarea
										v-model="progressForm.narrative"
										:rows="3"
										:placeholder="
											__(
												'e.g. Bays 3-4 complete; 285 of 380 m² done. Cube test taken.'
											)
										"
									/>
								</DeskField>
							</div>
						</DeskSection>

						<DeskSection
							id="labour-deployed-today"
							:title="__('Labour deployed today')"
							:cols="2"
						>
							<DeskField
								name="skilled_labour"
								:label="__('Skilled labour')"
								:hint="__('Count of skilled workers on site today')"
							>
								<DeskInput v-model="progressForm.skilledLabour" type="number" />
							</DeskField>
							<DeskField
								name="unskilled_labour"
								:label="__('Unskilled labour')"
								:hint="__('Count of unskilled workers / helpers')"
							>
								<DeskInput v-model="progressForm.unskilledLabour" type="number" />
							</DeskField>
						</DeskSection>

						<DeskSection id="site-conditions" :title="__('Site conditions')" :cols="2">
							<DeskField
								name="weather"
								:label="__('Weather')"
								:hint="__('Optional — only if it\'s worth recording.')"
							>
								<DeskSelect v-model="progressForm.weather">
									<option value="">{{ __("— No record —") }}</option>
									<option v-for="w in WEATHER_OPTIONS" :key="w" :value="w">
										{{ __(w) }}
									</option>
								</DeskSelect>
							</DeskField>
							<DeskField name="blocker_flag" :label="__('Blocker')">
								<label
									class="flex items-center gap-2 py-1 text-sm text-ink-700 cursor-pointer"
								>
									<input
										v-model="progressForm.blockerFlag"
										type="checkbox"
										class="h-3.5 w-3.5"
									/>
									{{ __("Flag a blocker on this entry") }}
								</label>
							</DeskField>
							<div v-if="progressForm.blockerFlag" class="md:col-span-2">
								<DeskField
									name="blocker_note"
									:label="__('Blocker detail')"
									required
									:hint="__('What blocked progress today?')"
									:error="progressErrors.blockerNote"
								>
									<DeskTextarea
										v-model="progressForm.blockerNote"
										:rows="2"
										:placeholder="
											__(
												'e.g. Afternoon shower delayed final bay by 2 hours'
											)
										"
										@input="clearProgressError('blockerNote')"
									/>
								</DeskField>
							</div>
						</DeskSection>

						<DeskSection id="attachments" :title="__('Attachments')" :cols="1">
							<input
								ref="progressFileInput"
								type="file"
								multiple
								class="hidden"
								@change="onProgressFilesPicked"
							/>
							<input
								ref="progressCameraInput"
								type="file"
								accept="image/*"
								capture="environment"
								class="hidden"
								@change="onProgressFilesPicked"
							/>
							<DeskField
								name="files"
								:label="__('Files')"
								:hint="
									__(
										'Site photos, QC reports, drawings — picked here and saved with the entry.'
									)
								"
							>
								<div class="space-y-2 py-1">
									<ul v-if="pendingAttachments.length" class="space-y-1.5">
										<li
											v-for="(att, idx) in pendingAttachments"
											:key="idx"
											class="flex items-center gap-2 px-2.5 py-1.5 bg-ink-50 border border-ink-200 text-xs"
											style="border-radius: 6px"
										>
											<img
												v-if="att.mime?.startsWith('image/') && att.url"
												:src="att.url"
												class="w-8 h-8 object-cover flex-shrink-0"
												style="border-radius: 4px"
												alt=""
											/>
											<svg
												v-else
												class="w-4 h-4 text-ink-500"
												viewBox="0 0 24 24"
												fill="none"
												stroke="currentColor"
												stroke-width="1.8"
												stroke-linecap="round"
												stroke-linejoin="round"
												aria-hidden="true"
												v-html="getWorkspaceIconPath('paperclip')"
											/>
											<span class="flex-1 min-w-0 truncate text-ink-800">{{
												att.fileName
											}}</span>
											<span class="text-[11px] text-ink-500 tabular-nums">{{
												fmtBytes(att.size)
											}}</span>
											<button
												type="button"
												class="text-ink-400 hover:text-danger-700 text-base leading-none"
												:aria-label="__('Remove')"
												@click="removePendingAttachment(idx)"
											>
												×
											</button>
										</li>
									</ul>
									<div class="flex items-center gap-2 flex-wrap">
										<button
											type="button"
											class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 inline-flex items-center gap-1"
											style="border-radius: 6px"
											@click="openProgressFilePicker"
										>
											<span class="text-sm leading-none">+</span>
											<span>{{
												pendingAttachments.length
													? __("Attach files")
													: __("Attach file")
											}}</span>
										</button>
										<button
											type="button"
											class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 inline-flex items-center gap-1.5"
											style="border-radius: 6px"
											@click="openProgressCamera"
										>
											<svg
												class="w-3.5 h-3.5"
												viewBox="0 0 24 24"
												fill="none"
												stroke="currentColor"
												stroke-width="1.8"
												stroke-linecap="round"
												stroke-linejoin="round"
												aria-hidden="true"
												v-html="getWorkspaceIconPath('camera')"
											/>
											<span>{{ __("Capture photo") }}</span>
										</button>
									</div>
								</div>
							</DeskField>
						</DeskSection>
					</ExtensionFormScope>
				</div>

				<!-- Modal footer (pinned) -->
				<footer
					class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2 flex-shrink-0 bg-white"
					style="border-radius: 0 0 12px 12px"
				>
					<button
						type="button"
						class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
						style="border-radius: 6px"
						@click="cancelProgressEntry"
					>
						{{ __("Cancel") }}
					</button>
					<button
						type="button"
						data-test="save-btn"
						class="desk-save-btn"
						:disabled="savingProgress"
						@click="saveProgressEntry"
					>
						{{ savingProgress ? __("Filing…") : __("File entry") }}
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>

<script setup>
// The Reject stage modal: asks for the mandatory rejection reason. The page runs the reject.
import { __ } from "@/utils/translate";
import DeskField from "@/components/desk/DeskField.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";

defineProps({
	open: { type: Boolean, default: false },
	stage: { type: Object, required: true },
	// "Reject" while the reject call runs (the buttons are disabled).
	workflowActing: { type: String, default: null },
});
const reason = defineModel("reason", { type: String, default: "" });
const error = defineModel("error", { type: String, default: "" });
const emit = defineEmits(["close", "submit"]);
</script>

<template>
	<!-- Reject modal -->
	<Teleport to="body">
		<div
			v-if="open"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-6"
			@click.self="emit('close')"
		>
			<div
				class="bg-white border border-ink-200 w-full max-w-lg shadow-fp-lg flex flex-col dark:bg-[#242424] dark:border-ink-700"
				style="border-radius: 12px"
				@click.stop
			>
				<header
					class="px-5 py-3 border-b border-ink-200 flex items-center justify-between flex-shrink-0 dark:border-ink-700"
					style="border-radius: 12px 12px 0 0"
				>
					<div class="min-w-0 flex-1">
						<h2 class="text-sm font-semibold text-ink-900 dark:text-[#F5F5F5]">
							{{ __("Reject stage") }}
						</h2>
						<p class="text-[11px] text-ink-500 mt-0.5 truncate">
							{{ stage.stageName }}
						</p>
					</div>
					<button
						type="button"
						class="text-ink-500 hover:text-ink-900 text-lg leading-none flex-shrink-0 ms-3 dark:text-ink-400 dark:hover:text-ink-200"
						:aria-label="__('Close')"
						@click="emit('close')"
					>
						×
					</button>
				</header>

				<div class="p-5">
					<DeskField :label="__('Rejection reason')" required :error="error">
						<DeskTextarea
							v-model="reason"
							data-test="reject-reason-input"
							:rows="4"
							:placeholder="__('Explain why this stage is being rejected…')"
							@input="error = ''"
						/>
					</DeskField>
					<p class="text-[11px] text-ink-500 mt-1.5">
						{{
							__(
								"This reason is recorded on the stage. Rejection is final for this stage. Use Revise afterwards to make a corrected copy."
							)
						}}
					</p>
				</div>

				<footer
					class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2 flex-shrink-0 dark:border-ink-700"
					style="border-radius: 0 0 12px 12px"
				>
					<button
						type="button"
						class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 dark:bg-ink-800 dark:border-ink-700 dark:text-ink-100 dark:hover:bg-ink-700"
						style="border-radius: 6px"
						:disabled="workflowActing === 'Reject'"
						@click="emit('close')"
					>
						{{ __("Cancel") }}
					</button>
					<button
						type="button"
						data-test="reject-submit"
						class="text-xs px-3 py-1.5 bg-danger-600 hover:bg-danger-700 text-white font-medium"
						style="border-radius: 6px"
						:disabled="workflowActing === 'Reject'"
						@click="emit('submit')"
					>
						{{ workflowActing === "Reject" ? __("Rejecting…") : __("Reject stage") }}
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>

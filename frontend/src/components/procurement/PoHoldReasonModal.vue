<script setup>
// "Reason for hold" for a Purchase Order: ERPNext's Hold dialog, one required text field. The
// parent puts the order on hold (set_purchase_order_status, which keeps the reason as ERPNext's
// "Reason for hold" timeline comment); this only collects the reason. On the z-[60] dialog layer:
// the sidebar is z-50.
import { ref, watch } from "vue";
import { __ } from "@/utils/translate";

const props = defineProps({
	open: { type: Boolean, default: false },
	poId: { type: String, default: "" },
	busy: { type: Boolean, default: false },
});
const emit = defineEmits(["close", "confirm"]);

const reason = ref("");
const error = ref("");
watch(
	() => props.open,
	(isOpen) => {
		if (isOpen) {
			reason.value = "";
			error.value = "";
		}
	}
);

function confirm() {
	const text = reason.value.trim();
	if (!text) {
		error.value = __("Say why the order is on hold.");
		return;
	}
	error.value = "";
	emit("confirm", text);
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="open"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-end sm:items-center justify-center sm:p-4"
			data-test="po-hold-modal"
			@click="emit('close')"
		>
			<div
				class="bg-white w-full sm:max-w-lg flex flex-col rounded-t-2xl sm:rounded-xl border border-ink-200 shadow-fp-lg"
				role="dialog"
				aria-labelledby="po-hold-title"
				@click.stop
			>
				<header
					class="px-5 py-3 border-b border-ink-200 flex items-center justify-between gap-3"
				>
					<div class="min-w-0">
						<h2 id="po-hold-title" class="text-sm font-semibold text-ink-900">
							{{ __("Put {0} on hold?", [poId]) }}
						</h2>
						<p class="text-[11px] text-ink-500 mt-0.5">
							{{
								__(
									"Receipts, bills and payments are blocked until the order is resumed."
								)
							}}
						</p>
					</div>
					<button
						type="button"
						class="w-9 h-9 -mr-1.5 flex items-center justify-center text-ink-500 hover:text-ink-900 hover:bg-ink-50 rounded-lg"
						:aria-label="__('Close')"
						@click="emit('close')"
					>
						✕
					</button>
				</header>
				<div class="p-5">
					<label class="block text-[11px] font-medium text-ink-700 mb-1"
						>{{ __("Reason for hold") }} <span class="text-danger-600">*</span></label
					>
					<textarea
						v-model="reason"
						rows="3"
						class="desk-input w-full"
						:placeholder="__('e.g. Supplier failed the last quality test')"
						data-test="po-hold-reason"
					></textarea>
					<p v-if="error" class="text-[11px] text-danger-700 mt-1">{{ error }}</p>
					<p v-else class="text-[11px] text-ink-500 mt-1">
						{{ __("Shown on the order's page while it is on hold.") }}
					</p>
				</div>
				<footer
					class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2"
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
						type="button"
						class="desk-save-btn"
						:disabled="busy"
						data-test="po-hold-confirm"
						@click="confirm"
					>
						{{ __("Put on hold") }}
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>

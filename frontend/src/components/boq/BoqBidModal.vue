<script setup>
// Raise a bid (Quotation or Tender) from an approved estimate. Opens the new bid on success.
import { ref } from "vue";
import { useRouter } from "vue-router";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import * as boqApi from "@/utils/boqApi";
import { showToast } from "@/utils/appToast";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

const props = defineProps({
	boq: { type: Object, required: true },
	// A bid can price every BOQ item, or roll each group into one lump-sum line: { item, group }.
	lineCounts: { type: Object, required: true },
});
const emit = defineEmits(["close"]);
const router = useRouter();

const form = ref({
	kind: props.boq.customer ? "Quotation" : "Tender",
	lineMode: "item",
	title: props.boq.title || "",
	deadline: "",
});
const busy = ref(false);
async function confirmCreateBid() {
	if (busy.value) return;
	if (form.value.kind === "Quotation" && !props.boq.customer) {
		showToast(
			__("Set a customer on the estimate to raise a quotation, or raise a tender."),
			"error"
		);
		return;
	}
	if (form.value.kind === "Tender" && !form.value.deadline) {
		showToast(__("A tender needs a submission deadline."), "error");
		return;
	}
	busy.value = true;
	try {
		const res = await boqApi.createBidFromBoq(
			props.boq.id,
			form.value.kind,
			form.value.lineMode,
			form.value.title?.trim() || null,
			form.value.kind === "Tender" ? form.value.deadline : null
		);
		emit("close");
		const path = res.doctype === "Quotation" ? "quotations" : "tenders";
		router.push(`/${path}/${encodeURIComponent(res.name)}`);
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to create the bid"), "error");
	} finally {
		busy.value = false;
	}
}
</script>

<template>
	<!-- ========== Raise-a-bid modal (estimate → Quotation / Tender) ========== -->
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
						{{ __("Create a bid from this estimate") }}
					</h2>
					<p class="text-[11px] text-ink-500 mt-0.5">
						{{
							__(
								"Snapshots this estimate's lines into a new Quotation or Tender you can price and send."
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
				<DeskField :label="__('Bid type')">
					<div class="grid grid-cols-2 gap-2">
						<button
							type="button"
							class="text-start border px-3 py-2.5 disabled:opacity-50 disabled:cursor-not-allowed"
							style="border-radius: 6px"
							:class="
								form.kind === 'Quotation'
									? 'border-brand-600 bg-brand-50'
									: 'border-ink-200'
							"
							:disabled="!boq.customer"
							@click="form.kind = 'Quotation'"
						>
							<div class="text-sm font-medium text-ink-900">
								{{ __("Quotation") }}
							</div>
							<div class="text-[11px] text-ink-500">
								{{
									boq.customer
										? __("A priced offer to {0}", [boq.customer])
										: __("Needs a customer on the estimate")
								}}
							</div>
						</button>
						<button
							type="button"
							class="text-start border px-3 py-2.5"
							style="border-radius: 6px"
							:class="
								form.kind === 'Tender'
									? 'border-brand-600 bg-brand-50'
									: 'border-ink-200'
							"
							@click="form.kind = 'Tender'"
						>
							<div class="text-sm font-medium text-ink-900">
								{{ __("Tender") }}
							</div>
							<div class="text-[11px] text-ink-500">
								{{ __("A formal tender submission") }}
							</div>
						</button>
					</div>
				</DeskField>

				<DeskField
					:label="__('Lines')"
					:hint="__('Price every item, or roll each group into a single lump-sum line.')"
				>
					<div class="grid grid-cols-2 gap-2">
						<button
							type="button"
							class="text-start border px-3 py-2.5"
							style="border-radius: 6px"
							:class="
								form.lineMode === 'item'
									? 'border-brand-600 bg-brand-50'
									: 'border-ink-200'
							"
							@click="form.lineMode = 'item'"
						>
							<div class="text-sm font-medium text-ink-900">
								{{ __("Per item") }}
							</div>
							<div class="text-[11px] text-ink-500">
								{{ __("{0} lines", [lineCounts.item]) }}
							</div>
						</button>
						<button
							type="button"
							class="text-start border px-3 py-2.5"
							style="border-radius: 6px"
							:class="
								form.lineMode === 'group'
									? 'border-brand-600 bg-brand-50'
									: 'border-ink-200'
							"
							@click="form.lineMode = 'group'"
						>
							<div class="text-sm font-medium text-ink-900">
								{{ __("Per group") }}
							</div>
							<div class="text-[11px] text-ink-500">
								{{ __("{0} lines", [lineCounts.group]) }}
							</div>
						</button>
					</div>
				</DeskField>

				<DeskField :label="__('Title')">
					<DeskInput
						v-model="form.title"
						:placeholder="__('e.g. Whitefield villa — interior fit-out')"
					/>
				</DeskField>

				<DeskField
					v-if="form.kind === 'Tender'"
					:label="__('Submission deadline')"
					required
				>
					<DeskInput v-model="form.deadline" type="date" />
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
					type="button"
					class="desk-save-btn"
					:disabled="busy"
					@click="confirmCreateBid"
				>
					{{ busy ? __("Creating…") : __("Create {0}", [__(form.kind)]) }}
				</button>
			</footer>
		</div>
	</div>
</template>

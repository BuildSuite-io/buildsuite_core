<script setup>
// Supplier bill Terms & conditions: shown on the bill too, not only while editing the draft.
import { defineAsyncComponent } from "vue";
import { __ } from "@/utils/translate";
// Heavy (TipTap) — loaded only when the bill has terms to show.
const RichTextEditor = defineAsyncComponent(() => import("@/components/RichTextEditor.vue"));

defineProps({ bill: { type: Object, required: true } });
</script>

<template>
	<!-- Terms & conditions: shown here too, not only while editing the draft. -->
	<section class="bg-white border border-ink-200 rounded-lg overflow-hidden" data-bill-terms>
		<header
			class="flex items-center justify-between px-4 py-2 bg-ink-50 border-b border-ink-200"
		>
			<div class="text-[11px] uppercase tracking-wider text-ink-600 font-medium">
				{{ __("Terms & conditions") }}
			</div>
			<span
				v-if="bill.terms"
				class="text-[10px] px-1.5 py-0.5 bg-ink-100 text-ink-600"
				style="border-radius: 9999px"
			>
				{{ bill.tc_name ? __("Template") : __("Manual") }}
			</span>
		</header>
		<div class="p-4">
			<RichTextEditor
				v-if="bill.terms"
				:model-value="bill.terms"
				:editable="false"
				min-height="auto"
			/>
			<p v-else class="text-sm text-ink-400">{{ __("No terms on this bill.") }}</p>
		</div>
	</section>
</template>

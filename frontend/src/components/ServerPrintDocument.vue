<script setup>
// Server-rendered print document — renders a doctype's Frappe Print Format inside the
// SPA. The body is whatever Desk would print: the doctype's DEFAULT Print Format
// (Customize Form → "Default Print Format") and the default / document Letter Head.
// Change the default in Desk and this view follows — no code change. PDF export is
// window.print() + the global @media print rules in style.css (hide chrome, white A4).
//
// Replaces the old bespoke per-doctype Vue layouts, which hardcoded the design and so
// never reflected the Desk print format / letter head.

import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { getPrintHtml } from "@/data/printApi";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

const props = defineProps({
	doctype: { type: String, required: true },
	name: { type: String, required: true },
	backTo: { type: String, default: "" },
	backLabel: { type: String, default: "Back" },
	// Optional: fetch the print HTML some other way, as `async () => ({ html, style })`. For a
	// document that prints one copy per party (a Request for Quotation, addressed to one of its
	// suppliers) the caller passes a loader for the copy picked; a new function reloads the view.
	// Unset, the doctype's default Print Format is rendered, as before.
	loader: { type: Function, default: null },
});
const router = useRouter();

const html = ref("");
const style = ref("");
const loading = ref(true);

// A <style> element inserted via innerHTML is parsed and applied by the browser, so the
// print format's own CSS rides along with its markup. Only rendered when we have HTML.
const rendered = computed(() =>
	html.value ? `<style>${style.value || ""}</style>${html.value}` : ""
);

function printDoc() {
	window.print();
}
function goBack() {
	if (props.backTo) router.push(props.backTo);
}

// Each load is numbered; only the latest one may write, so a slow earlier response (e.g. the
// copy for the supplier picked before) can't land on top of the one now asked for.
let latest = 0;
async function load() {
	const mine = ++latest;
	loading.value = true;
	html.value = "";
	style.value = "";
	try {
		const res = props.loader
			? await props.loader()
			: await getPrintHtml(props.doctype, props.name);
		if (mine !== latest) return;
		html.value = res?.html || "";
		style.value = res?.style || "";
	} catch (err) {
		if (mine === latest) showToast(err.message || __("Failed to load print"), "error");
	} finally {
		if (mine === latest) loading.value = false;
	}
}
watch(() => [props.doctype, props.name, props.loader], load, { immediate: true });
</script>

<template>
	<div class="bg-white min-h-full report-root print-document">
		<!-- ===== Control bar (hidden in print) ===== -->
		<header class="border-b border-ink-200 bg-white sticky top-0 z-10 print:hidden">
			<div class="max-w-4xl mx-auto px-6 py-3 flex items-center gap-3">
				<button
					v-if="backTo"
					@click="goBack"
					class="text-xs text-ink-600 hover:text-ink-900 flex items-center gap-1"
				>
					<span class="bidi-arrow">←</span><span>{{ backLabel }}</span>
				</button>
				<!-- Extra controls for this document (e.g. which supplier the copy is for). -->
				<slot name="controls" />
				<button
					v-if="html"
					@click="printDoc"
					class="ms-auto text-xs px-3 py-1.5 rounded bg-ink-900 text-white hover:bg-ink-800 flex items-center gap-1.5"
					:title="__('Opens the browser print dialog. Pick \'Save as PDF\' to export.')"
				>
					<svg
						class="w-3.5 h-3.5"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.75"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
					>
						<polyline points="6 9 6 2 18 2 18 9" />
						<path
							d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"
						/>
						<rect x="6" y="14" width="12" height="8" />
					</svg>
					<span>{{ __("Export PDF") }}</span>
				</button>
				<slot name="actions" />
			</div>
		</header>

		<!-- Shown above the document on screen, never printed (e.g. the email that carries it). -->
		<div v-if="$slots.above" class="max-w-4xl mx-auto px-6 pt-6 print:hidden">
			<slot name="above" />
		</div>

		<!-- ===== Document (Frappe print format HTML + its style) ===== -->
		<main
			v-if="html"
			class="report-content max-w-4xl mx-auto px-6 py-8"
			v-html="rendered"
		></main>

		<!-- Loading / not found -->
		<main
			v-else-if="loading"
			class="max-w-4xl mx-auto px-6 py-16 text-center text-sm text-ink-500"
		>
			{{ __("Loading…") }}
		</main>
		<main v-else class="max-w-4xl mx-auto px-6 py-16 text-center">
			<div class="text-sm text-ink-700 mb-2">
				{{ __("No printable document for") }} <span class="font-mono">{{ name }}</span
				>.
			</div>
			<button v-if="backTo" @click="goBack" class="text-xs text-brand-700 hover:underline">
				<span class="bidi-arrow">←</span> {{ backLabel }}
			</button>
		</main>
	</div>
</template>

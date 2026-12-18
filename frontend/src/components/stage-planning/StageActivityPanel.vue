<script setup>
// SAW-013 — the Activity panel: the stage's creation and workflow transitions (actor +
// timestamp), from get_stage_activity (loaded by the page).
import { __ } from "@/utils/translate";
import { isArabicUi, dateLocale, LATN_DATE } from "@/utils/format";

defineProps({
	// [{ type, text, by, by_name, at }], oldest first.
	activityEntries: { type: Array, default: () => [] },
});

const ACTIVITY_GLYPHS = {
	created: { glyph: "✓", cls: "text-ink-500" },
	submitted: { glyph: "⌛", cls: "text-info-700" },
	approved: { glyph: "✓", cls: "text-success-700" },
	rejected: { glyph: "✕", cls: "text-danger-700" },
	revised: { glyph: "↺", cls: "text-warning-700" },
	cancelled: { glyph: "⊘", cls: "text-ink-500" },
	info: { glyph: "•", cls: "text-ink-500" },
};
function activityGlyph(type) {
	return ACTIVITY_GLYPHS[type]?.glyph || "•";
}
function activityGlyphCls(type) {
	return ACTIVITY_GLYPHS[type]?.cls || "text-ink-500";
}
function activityWhen(at) {
	if (!at) return "";
	const d = new Date(String(at).replace(" ", "T"));
	return isNaN(d) ? at : d.toLocaleString(isArabicUi() ? dateLocale() : undefined, LATN_DATE);
}
</script>

<template>
	<!-- Activity — workflow transition timeline (actor + timestamp) -->
	<section
		data-test="stage-activity"
		class="mb-6 border border-ink-200 dark:border-ink-700"
		style="border-radius: 6px"
	>
		<header
			class="px-4 py-2.5 border-b border-ink-200 bg-ink-50 dark:bg-ink-800 dark:border-ink-700"
			style="border-radius: 6px 6px 0 0"
		>
			<div class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">
				{{ __("Activity") }}
			</div>
		</header>
		<div v-if="activityEntries.length" class="divide-y divide-ink-100 dark:divide-ink-800">
			<div
				v-for="(entry, i) in activityEntries"
				:key="i"
				class="px-4 py-2.5 flex items-start gap-3"
			>
				<span
					:class="activityGlyphCls(entry.type)"
					class="inline-flex items-center justify-center w-5 h-5 text-sm flex-shrink-0 leading-none"
					>{{ activityGlyph(entry.type) }}</span
				>
				<div class="min-w-0 flex-1">
					<div class="text-sm text-ink-800 dark:text-[#D4D4D4]">
						{{ entry.text || entry.type }}
					</div>
					<div class="text-[11px] text-ink-500 mt-0.5">
						{{ __("by") }} {{ entry.by_name || entry.by }} ·
						{{ activityWhen(entry.at) }}
					</div>
				</div>
			</div>
		</div>
		<div v-else class="px-4 py-3 text-xs text-ink-400 italic">
			{{ __("No activity yet.") }}
		</div>
	</section>
</template>

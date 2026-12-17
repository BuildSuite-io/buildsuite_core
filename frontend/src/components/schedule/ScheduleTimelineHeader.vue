<script setup>
// The timeline's header strip: month ticks, the zoom's sub-ticks and the project boundary pill.
import { HEADER_HEIGHT, fmtShort } from "@/composables/useScheduleTimeline";

defineProps({
	monthTicks: { type: Array, default: () => [] },
	subTicks: { type: Array, default: () => [] },
	projectBand: { type: Object, default: null },
});
</script>

<template>
	<div
		class="absolute top-0 start-0 end-0 bg-ink-50 border-b border-ink-200"
		:style="{ height: HEADER_HEIGHT + 'px' }"
	>
		<div class="relative border-b border-ink-200" style="height: 24px">
			<div
				v-for="(m, i) in monthTicks"
				:key="'m-' + i"
				class="absolute top-0 px-2 py-1 text-[11px] text-ink-700 font-medium whitespace-nowrap border-s border-ink-200"
				:style="{ left: m.x + 'px', height: '24px' }"
			>
				{{ m.label }}
			</div>
		</div>
		<div class="relative" style="height: 32px">
			<div
				v-for="(s, i) in subTicks"
				:key="'s-' + i"
				class="absolute top-0 px-1 py-1 text-[10px] text-ink-500 whitespace-nowrap border-s border-ink-100"
				:style="{ left: s.x + 'px', height: '32px' }"
			>
				{{ s.label }}
			</div>
		</div>
		<!-- S164 — project boundary band row (months 24 + sub-ticks 32 + this 14) -->
		<div class="relative bg-white" style="height: 14px">
			<div
				v-if="projectBand"
				class="absolute flex items-center px-2 font-medium text-brand-700 truncate"
				:style="{
					left: projectBand.startX + 'px',
					width: Math.max(40, projectBand.endX - projectBand.startX) + 'px',
					top: '2px',
					height: '10px',
					background: 'rgba(22, 163, 74, 0.18)',
					border: '1px solid rgba(22, 163, 74, 0.55)',
					borderRadius: '2px',
				}"
				:title="
					projectBand.name +
					' · ' +
					fmtShort(projectBand.startISO) +
					' → ' +
					fmtShort(projectBand.endISO)
				"
			>
				<span class="truncate text-[9px] leading-none"
					>{{ fmtShort(projectBand.startISO) }}
					<span class="bidi-arrow">→</span>
					{{ fmtShort(projectBand.endISO) }}</span
				>
			</div>
		</div>
	</div>
</template>

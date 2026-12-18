<script setup>
// The legend under the Gantt: bar types, statuses, the stage planned-end tick and Today.
import { __ } from "@/utils/translate";

defineProps({
	groupBy: { type: String, required: true },
	diamondBaseFill: { type: String, required: true },
	diamondBaseStroke: { type: String, required: true },
});
</script>

<template>
	<div
		class="mt-3 px-3 py-2 bg-white border border-ink-200 rounded-lg space-y-1.5 text-xs text-ink-600"
	>
		<div class="flex items-center gap-4 flex-wrap">
			<span class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">{{
				__("Type")
			}}</span>
			<div class="flex items-center gap-1.5">
				<span class="inline-block w-5 h-2.5 rounded bg-brand-500"></span
				><span>{{ __("Activity") }}</span>
			</div>
			<div class="flex items-center gap-1.5">
				<svg width="14" height="14" viewBox="0 0 14 14">
					<polygon
						points="7,1 13,7 7,13 1,7"
						:fill="diamondBaseFill"
						:stroke="diamondBaseStroke"
					/>
				</svg>
				<span>{{ __("Milestone") }}</span>
			</div>
			<div class="flex items-center gap-1.5">
				<span
					class="inline-block w-5 h-2.5 rounded bg-info-500"
					style="border: 1.5px dashed #1e293b"
				></span
				><span>{{ __("Inspection") }}</span>
			</div>
		</div>
		<div class="flex items-center gap-4 flex-wrap">
			<span class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">{{
				__("Status")
			}}</span>
			<div class="flex items-center gap-1.5">
				<span
					class="inline-block w-5 h-2.5 rounded bg-success-100 border border-success-700 relative overflow-hidden"
					><span class="absolute inset-y-0 start-0 w-full bg-success-600"></span></span
				>{{ __("Completed") }}
			</div>
			<div class="flex items-center gap-1.5">
				<span
					class="inline-block w-5 h-2.5 rounded bg-brand-100 border border-brand-700 relative overflow-hidden"
					><span class="absolute inset-y-0 start-0 w-3/5 bg-brand-600"></span></span
				>{{ __("In Progress") }}
			</div>
			<div class="flex items-center gap-1.5">
				<span
					class="inline-block w-5 h-2.5 rounded bg-ink-100 border border-ink-400"
				></span
				>{{ __("Yet To Start") }}
			</div>
			<div class="flex items-center gap-1.5">
				<span
					class="inline-block w-5 h-2.5 rounded gantt-in-delay-track border border-warning-700 relative overflow-hidden"
					><span class="absolute inset-y-0 start-0 w-2/5 bg-warning-600"></span></span
				>{{ __("In Delay") }}
			</div>
			<div class="flex items-center gap-1.5">
				<span
					class="inline-block w-5 h-2.5 rounded bg-ink-200 border border-ink-600"
				></span
				>{{ __("Blocked") }}
			</div>
			<div class="flex items-center gap-1.5">
				<span
					class="inline-block w-5 h-2.5 rounded bg-danger-100 border border-danger-700 relative overflow-hidden"
					><span class="absolute inset-y-0 start-0 w-3/5 bg-danger-600"></span></span
				>{{ __("Schedule conflict") }}
			</div>
			<div class="flex items-center gap-1.5">
				<span
					class="inline-block w-5 h-2.5 rounded bg-brand-100 border border-brand-700 ring-2 ring-warning-500 ring-offset-1 relative overflow-hidden"
					><span class="absolute inset-y-0 start-0 w-3/5 bg-brand-600"></span></span
				>{{ __("Overdue") }} <span class="text-ink-500">⏱</span>
			</div>
			<div v-if="groupBy === 'stage'" class="ms-auto flex items-center gap-1.5">
				<span class="inline-block w-0.5 h-3 bg-ink-900"></span
				>{{ __("Stage planned end") }}
			</div>
			<div class="flex items-center gap-1.5" :class="{ 'ms-auto': groupBy !== 'stage' }">
				<span class="w-px h-3 bg-danger-500/60"></span>{{ __("Today") }}
			</div>
		</div>
	</div>
</template>

<script setup>
// The Gantt's right pane: header strip, row backgrounds, stage / WP summary bars, dependency
// arrows, undated-row placement, task bars, milestone diamonds, the drag-to-link ghost, the
// today marker and the project boundary band. Geometry comes from useScheduleTimeline; every
// mouse / wheel interaction is raised as an event (with the DOM event) for the page to run.
// `timelineRef` (the scroll container) is exposed for the page's Today / hit-testing.
import { ref } from "vue";
import ScheduleTimelineHeader from "@/components/schedule/ScheduleTimelineHeader.vue";
import {
	HEADER_HEIGHT,
	ROW_HEIGHT,
	BAR_HEIGHT,
	SUMMARY_BAR_HEIGHT,
	SUMMARY_PAD_Y,
	DIAMOND_W,
	ROW_PAD_Y,
	fmtShort,
} from "@/composables/useScheduleTimeline";
import { __ } from "@/utils/translate";

defineProps({
	viewMode: { type: String, required: true },
	timelineWidth: { type: Number, required: true },
	timelineHeight: { type: Number, required: true },
	effectiveBodyHeight: { type: Number, required: true },
	layoutRows: { type: Array, default: () => [] },
	summaryBars: { type: Array, default: () => [] },
	arrows: { type: Array, default: () => [] },
	bars: { type: Array, default: () => [] },
	monthTicks: { type: Array, default: () => [] },
	subTicks: { type: Array, default: () => [] },
	projectBand: { type: Object, default: null },
	depGhost: { type: Object, default: null },
	undatedHover: { type: Object, default: null },
	todayX: { type: Number, default: 0 },
	strideWidth: { type: Number, required: true },
	canEditTask: { type: Function, required: true },
	diamondBaseFill: { type: String, required: true },
	diamondBaseStroke: { type: String, required: true },
	diamondTextClass: { type: String, required: true },
});
const emit = defineEmits([
	"zoom-wheel",
	"bar-mousedown",
	"arrow-handle-mousedown",
	"arrow-click",
	"undated-mousemove",
	"undated-mouseleave",
	"undated-click",
]);

const timelineRef = ref(null);
defineExpose({ timelineRef });

// S163 — high contrast: the bar is a LIGHT track (status-tinted -100 bg + -700
// border); the inner progress div carries the SATURATED -600 fill sized to
// progress%. Reads instantly in both light + dark mode.
function barClass(task) {
	if (task.schedule_conflict) return "bg-danger-100 border-danger-700";
	if (task.status === "Completed") return "bg-success-100 border-success-700";
	if (task.status === "In Progress") return "bg-brand-100 border-brand-700";
	// In Delay uses .gantt-in-delay-track (same rgba(245,158,11,0.48) in light
	// and dark mode) + the saturated -600 progress fill on top.
	if (task.status === "In Delay") return "gantt-in-delay-track border-warning-700";
	if (task.status === "Blocked") return "bg-ink-200 border-ink-600";
	return "bg-ink-100 border-ink-400";
}
function barFillClass(task) {
	if (task.schedule_conflict) return "bg-danger-600";
	if (task.status === "Completed") return "bg-success-600";
	if (task.status === "In Progress") return "bg-brand-600";
	if (task.status === "In Delay") return "bg-warning-600";
	if (task.status === "Blocked") return "bg-ink-500";
	return "bg-ink-300";
}

function onTimelineWheel(e) {
	emit("zoom-wheel", e);
}
function onBarMouseDown(task, e, mode) {
	emit("bar-mousedown", task, e, mode);
}
function onArrowHandleMouseDown(task, e) {
	emit("arrow-handle-mousedown", task, e);
}
function onArrowClick(arrow, e) {
	emit("arrow-click", arrow, e);
}
function onUndatedRowMouseMove(task, e) {
	emit("undated-mousemove", task, e);
}
function onUndatedRowMouseLeave() {
	emit("undated-mouseleave");
}
function onUndatedRowClick(task) {
	emit("undated-click", task);
}
</script>

<template>
	<div
		ref="timelineRef"
		dir="ltr"
		class="flex-1 overflow-x-auto overflow-y-hidden relative"
		@wheel="onTimelineWheel"
	>
		<div
			:style="{
				width: timelineWidth + 'px',
				height: HEADER_HEIGHT + effectiveBodyHeight + 'px',
			}"
			class="relative"
		>
			<!-- Header strip -->
			<ScheduleTimelineHeader
				:month-ticks="monthTicks"
				:sub-ticks="subTicks"
				:project-band="projectBand"
			/>

			<!-- Body -->
			<div
				:style="{
					position: 'absolute',
					top: HEADER_HEIGHT + 'px',
					left: 0,
					right: 0,
					height: timelineHeight + 'px',
				}"
			>
				<!-- Row backgrounds -->
				<div
					v-for="(r, idx) in layoutRows"
					:key="'row-' + r.kind + '-' + (r.task?.id || r.key) + '-' + idx"
					:style="{
						position: 'absolute',
						top: r.rowY + 'px',
						left: 0,
						width: '100%',
						height: ROW_HEIGHT + 'px',
					}"
					:class="[
						r.kind === 'group'
							? 'bg-ink-50/60 border-b border-ink-200'
							: idx % 2
							? 'bg-ink-50/20'
							: '',
					]"
				></div>

				<!-- Summary bars -->
				<div
					v-for="sb in summaryBars"
					:key="'sum-' + sb.group.key"
					:style="{
						position: 'absolute',
						top: sb.rowY + SUMMARY_PAD_Y + 'px',
						left: sb.hasBar ? sb.x + 'px' : '0px',
						width: sb.hasBar ? sb.width + 'px' : '0',
						height: SUMMARY_BAR_HEIGHT + 'px',
					}"
				>
					<template v-if="sb.hasBar">
						<div
							class="absolute inset-0 bg-ink-200/60 rounded-sm pointer-events-none"
						></div>
						<div
							v-if="sb.fillPx > 0"
							class="absolute start-0 top-0 bottom-0 bg-brand-500/70 rounded-s-sm pointer-events-none"
							:style="{ width: sb.fillPx + 'px' }"
						></div>
					</template>
				</div>
				<div
					v-for="sb in summaryBars"
					:key="'late-' + sb.group.key"
					v-show="sb.hasBar && sb.lateStartX !== null"
					:style="{
						position: 'absolute',
						top: sb.rowY + SUMMARY_PAD_Y + 'px',
						left: sb.lateStartX + 'px',
						width: sb.lateWidth + 'px',
						height: SUMMARY_BAR_HEIGHT + 'px',
					}"
					class="bg-warning-500/60 border border-warning-700 rounded-sm pointer-events-none"
				></div>
				<template v-for="sb in summaryBars" :key="'tick-' + sb.group.key">
					<div
						v-if="sb.hasBar && sb.plannedTickX !== null"
						:style="{
							position: 'absolute',
							top: sb.rowY + SUMMARY_PAD_Y + 'px',
							left: sb.plannedTickX - 1 + 'px',
							width: '2px',
							height: SUMMARY_BAR_HEIGHT + 'px',
						}"
						class="bg-ink-900 cursor-help"
						:title="__('Stage planned end') + ' · ' + fmtShort(sb.group.plannedEnd)"
					></div>
				</template>

				<!-- Arrows -->
				<svg
					:width="timelineWidth"
					:height="timelineHeight"
					class="absolute top-0 start-0 pointer-events-none"
				>
					<defs>
						<marker
							id="arrowhead-grey"
							viewBox="0 0 10 10"
							refX="9"
							refY="5"
							markerWidth="6"
							markerHeight="6"
							orient="auto-start-reverse"
						>
							<path d="M 0 0 L 10 5 L 0 10 z" fill="#737373" />
						</marker>
						<marker
							id="arrowhead-red"
							viewBox="0 0 10 10"
							refX="9"
							refY="5"
							markerWidth="6"
							markerHeight="6"
							orient="auto-start-reverse"
						>
							<path d="M 0 0 L 10 5 L 0 10 z" fill="#DC2626" />
						</marker>
					</defs>
					<g v-for="arrow in arrows" :key="arrow.dep.id">
						<path
							:d="arrow.path"
							fill="none"
							stroke="transparent"
							stroke-width="14"
							class="pointer-events-auto cursor-pointer hit-fat"
							@click="onArrowClick(arrow, $event)"
						/>
						<path
							:d="arrow.path"
							fill="none"
							:stroke="arrow.isViolated ? '#DC2626' : '#737373'"
							stroke-width="1.5"
							:marker-end="
								arrow.isViolated ? 'url(#arrowhead-red)' : 'url(#arrowhead-grey)'
							"
							class="pointer-events-none"
						/>
					</g>
				</svg>

				<!-- Undated row hit-areas -->
				<div
					v-for="b in bars.filter((x) => x.undated)"
					:key="'undated-' + b.task.id"
					:style="{
						position: 'absolute',
						top: b.rowY + 'px',
						left: 0,
						width: timelineWidth + 'px',
						height: ROW_HEIGHT + 'px',
					}"
					:class="canEditTask(b.task) ? 'cursor-pointer' : 'cursor-default'"
					@mousemove="onUndatedRowMouseMove(b.task, $event)"
					@mouseleave="onUndatedRowMouseLeave"
					@click="onUndatedRowClick(b.task)"
				>
					<span
						v-if="!undatedHover || undatedHover.taskId !== b.task.id"
						class="absolute start-2 top-1/2 -translate-y-1/2 text-[10px] text-ink-400 italic select-none pointer-events-none"
						>{{
							canEditTask(b.task)
								? __(
										"Hover and click to place a 1-{0} block · drag the edges after to extend",
										[viewMode]
								  )
								: __("No timeline set")
						}}</span
					>
					<div
						v-if="undatedHover && undatedHover.taskId === b.task.id"
						class="absolute border-2 border-dashed border-brand-700 bg-brand-500/50 rounded flex items-center text-[10px] text-white font-medium px-1 pointer-events-none"
						:style="{
							left: undatedHover.ghostX + 'px',
							top: ROW_PAD_Y + 'px',
							width: strideWidth + 'px',
							height: BAR_HEIGHT + 'px',
						}"
					>
						<span class="truncate">+ {{ fmtShort(undatedHover.ghostStartISO) }}</span>
					</div>
				</div>
				<!-- Activity / Inspection bars -->
				<div
					v-for="b in bars.filter((x) => !x.undated && !x.isMilestone)"
					:key="'bar-' + b.task.id"
					:data-bar-task-id="b.task.id"
					:style="{
						position: 'absolute',
						top: b.y + 'px',
						left: b.x + 'px',
						width: b.width + 'px',
						height: BAR_HEIGHT + 'px',
					}"
					:class="[
						'rounded flex items-center text-[10px] text-ink-900 px-1 group select-none transition-shadow hover:shadow-md relative',
						barClass(b.task),
						b.isInspection ? 'border border-dashed' : 'border',
						b.isOverdue && !b.task.schedule_conflict && b.task.status !== 'In Delay'
							? 'ring-1 ring-warning-500 ring-offset-1'
							: '',
						canEditTask(b.task) ? 'cursor-move' : 'cursor-default',
					]"
					:title="
						b.task.schedule_conflict
							? b.task.name + ' — ' + b.task.conflict_reason
							: b.task.name +
							  ' · ' +
							  fmtShort(b.task.startDate) +
							  ' → ' +
							  fmtShort(b.task.endDate) +
							  ' · ' +
							  b.task.progress +
							  '%' +
							  (b.isOverdue ? ' · ' + __('OVERDUE') : '') +
							  (b.isInspection ? ' · ' + __('Inspection') : '')
					"
					@mousedown="onBarMouseDown(b.task, $event, 'move')"
				>
					<div
						v-if="b.task.progress > 0"
						:class="[
							'absolute top-0 bottom-0 start-0 rounded-s pointer-events-none',
							barFillClass(b.task),
						]"
						:style="{ width: Math.min(100, b.task.progress) + '%' }"
					></div>
					<div
						v-if="canEditTask(b.task)"
						class="absolute start-0 top-0 bottom-0 w-2 cursor-w-resize hover:bg-white/30 z-10"
						@mousedown.stop="onBarMouseDown(b.task, $event, 'resize-start')"
					></div>
					<div
						v-if="canEditTask(b.task)"
						class="absolute end-0 top-0 bottom-0 w-2 cursor-e-resize hover:bg-white/30 z-10"
						@mousedown.stop="onBarMouseDown(b.task, $event, 'resize-end')"
					></div>
					<span
						v-if="b.width > 60"
						class="relative truncate flex-1 font-medium z-[5] gantt-bar-label"
					>
						{{ b.task.name }}
					</span>
					<span v-else-if="b.width > 24" class="relative truncate z-[5] gantt-bar-label"
						>{{ b.task.progress }}%</span
					>
					<span
						v-if="
							b.isOverdue &&
							!b.task.schedule_conflict &&
							b.task.status !== 'In Delay' &&
							b.width > 18
						"
						class="relative ms-auto text-[11px] leading-none text-white z-[5]"
						:title="__('Overdue')"
						>⏱</span
					>
					<div
						v-if="canEditTask(b.task)"
						data-link-arrow="true"
						class="absolute -end-4 top-1/2 -translate-y-1/2 w-4 h-4 rounded-full bg-white border-2 border-brand-700 cursor-crosshair opacity-50 group-hover:opacity-100 z-20 shadow transition-opacity"
						:title="__('Drag to another task to create a Finish-to-Start dependency')"
						@mousedown.stop="onArrowHandleMouseDown(b.task, $event)"
					></div>
				</div>

				<!-- Milestone diamonds -->
				<div
					v-for="b in bars.filter((x) => !x.undated && x.isMilestone)"
					:key="'ms-' + b.task.id"
					:data-bar-task-id="b.task.id"
					:style="{
						position: 'absolute',
						top: b.rowY + 'px',
						left: b.x - DIAMOND_W / 2 + 'px',
						height: ROW_HEIGHT + 'px',
						pointerEvents: 'none',
					}"
					class="group select-none flex items-center"
					:title="
						b.task.schedule_conflict
							? b.task.name + ' — ' + b.task.conflict_reason
							: b.task.name +
							  ' · ' +
							  __('Milestone') +
							  ' · ' +
							  fmtShort(b.task.endDate) +
							  (b.isOverdue ? ' · ' + __('OVERDUE') : '')
					"
				>
					<svg :width="DIAMOND_W" :height="ROW_HEIGHT" class="flex-shrink-0">
						<polygon
							:points="`${DIAMOND_W / 2},${(ROW_HEIGHT - 14) / 2} ${DIAMOND_W - 1},${
								ROW_HEIGHT / 2
							} ${DIAMOND_W / 2},${(ROW_HEIGHT + 14) / 2} 1,${ROW_HEIGHT / 2}`"
							:fill="
								b.task.progress === 100 || b.task.status === 'Completed'
									? '#16A34A'
									: b.task.schedule_conflict
									? '#DC2626'
									: diamondBaseFill
							"
							:stroke="
								b.task.schedule_conflict
									? '#7F1D1D'
									: b.isOverdue
									? '#D97706'
									: diamondBaseStroke
							"
							:stroke-width="b.task.schedule_conflict || b.isOverdue ? '2' : '1'"
							:class="canEditTask(b.task) ? 'cursor-move' : 'cursor-default'"
							style="pointer-events: auto"
							@mousedown="onBarMouseDown(b.task, $event, 'move')"
						/>
					</svg>
					<span
						class="ms-1 truncate text-[10px] font-medium max-w-[140px]"
						:class="
							b.isOverdue && !b.task.schedule_conflict
								? 'text-warning-700'
								: diamondTextClass
						"
						style="pointer-events: none"
						>{{ b.task.name
						}}<span v-if="b.isOverdue && !b.task.schedule_conflict" class="ms-1"
							>⏱</span
						></span
					>
					<div
						v-if="canEditTask(b.task)"
						data-link-arrow="true"
						class="absolute w-4 h-4 rounded-full bg-white border-2 border-brand-700 cursor-crosshair opacity-50 group-hover:opacity-100 z-20 shadow transition-opacity"
						:style="{
							left: DIAMOND_W - 2 + 'px',
							top: (ROW_HEIGHT - 16) / 2 + 'px',
							pointerEvents: 'auto',
						}"
						:title="__('Drag to another task to create a Finish-to-Start dependency')"
						@mousedown.stop="onArrowHandleMouseDown(b.task, $event)"
					></div>
				</div>

				<!-- Ghost dependency arrow (drag-to-create preview) -->
				<svg
					v-if="depGhost"
					class="absolute top-0 start-0 pointer-events-none z-30"
					:width="timelineWidth"
					:height="timelineHeight"
				>
					<line
						:x1="depGhost.x1"
						:y1="depGhost.y1"
						:x2="depGhost.x2"
						:y2="depGhost.y2"
						stroke="#16A34A"
						stroke-width="2"
						stroke-dasharray="4 4"
					/>
				</svg>

				<!-- Today marker -->
				<div
					v-if="todayX > 0 && todayX < timelineWidth"
					class="absolute top-0 bottom-0 w-px bg-danger-500/60 pointer-events-none z-10"
					:style="{ left: todayX + 'px' }"
				></div>

				<!-- S164 — project boundary band: soft in-bounds tint + dashed start/end markers -->
				<template v-if="projectBand">
					<div
						class="absolute pointer-events-none"
						:style="{
							left: Math.max(0, projectBand.startX) + 'px',
							width:
								Math.max(
									0,
									Math.min(timelineWidth, projectBand.endX) -
										Math.max(0, projectBand.startX)
								) + 'px',
							top: '0px',
							bottom: '0px',
							background: 'rgba(34, 197, 94, 0.04)',
							zIndex: 1,
						}"
					></div>
					<div
						class="absolute pointer-events-none"
						:style="{
							left: projectBand.startX + 'px',
							top: '0px',
							bottom: '0px',
							width: '0',
							borderLeft: '2px dashed rgba(22, 163, 74, 0.7)',
							zIndex: 3,
						}"
					></div>
					<div
						class="absolute pointer-events-none"
						:style="{
							left: projectBand.endX + 'px',
							top: '0px',
							bottom: '0px',
							width: '0',
							borderLeft: '2px dashed rgba(22, 163, 74, 0.7)',
							zIndex: 3,
						}"
					></div>
				</template>
			</div>
		</div>
	</div>
</template>

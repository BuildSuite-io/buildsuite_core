<script setup>
// Progress over time against the plan, with the people on site under it on the same dates. Two
// charts on one time axis; the plan is context, so it is grey and dashed.
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { fmtDate, dateLocale, LATN_DATE } from "@/utils/format";
import { addDays, daysApart } from "@/utils/siteDiary";
import { __ } from "@/utils/translate";

const props = defineProps({
	history: { type: Array, required: true }, // [{ date, pct }], oldest first
	people: { type: Array, default: () => [] }, // [{ week, people }], weeks counted from `from`
	from: { type: String, required: true },
	to: { type: String, required: true },
	planStart: { type: String, default: "" },
	planEnd: { type: String, default: "" },
});

const box = ref(null);
const width = ref(640);
const hover = ref(null);
let observer;
onMounted(() => {
	observer = new ResizeObserver(([e]) => {
		width.value = Math.max(280, Math.round(e.contentRect.width));
	});
	observer.observe(box.value);
});
onBeforeUnmount(() => observer?.disconnect());

const LEFT = 38;
const RIGHT = 12;
const TOP = 10;
const HEIGHT = 170;
const PEOPLE_HEIGHT = 56;

const plot = computed(() => width.value - LEFT - RIGHT);
const span = computed(() => Math.max(1, daysApart(props.from, props.to)));
const x = (d) => LEFT + (daysApart(props.from, d) / span.value) * plot.value;
const y = (pct) => TOP + (1 - pct / 100) * (HEIGHT - TOP);

function plannedAt(d) {
	if (!props.planStart || !props.planEnd) return null;
	const total = daysApart(props.planStart, props.planEnd);
	if (total <= 0) return null;
	return Math.max(0, Math.min(100, (daysApart(props.planStart, d) / total) * 100));
}
function actualAt(d) {
	let pct = 0;
	for (const h of props.history) {
		if (h.date > d) break;
		pct = h.pct;
	}
	return pct;
}
// Progress holds between updates, so the line steps rather than slopes.
const donePath = computed(() =>
	props.history
		.map((h, i) => (i ? `H${x(h.date)}V${y(h.pct)}` : `M${x(h.date)},${y(h.pct)}`))
		.join("")
);
const planPath = computed(() => {
	if (plannedAt(props.to) === null) return "";
	return [props.from, props.planStart, props.planEnd, props.to]
		.filter((d) => d >= props.from && d <= props.to)
		.sort()
		.map((d, i) => `${i ? "L" : "M"}${x(d)},${y(plannedAt(d))}`)
		.join("");
});
const months = computed(() => {
	const out = [];
	let [year, month] = props.from.split("-").map(Number);
	for (;;) {
		month += 1;
		if (month > 12) {
			month = 1;
			year += 1;
		}
		const d = `${year}-${String(month).padStart(2, "0")}-01`;
		if (d > props.to) break;
		const text = new Date(`${d}T00:00:00`).toLocaleDateString(dateLocale(), {
			...LATN_DATE,
			month: "short",
			...(month === 1 ? { year: "2-digit" } : {}),
		});
		out.push({ d, x: x(d), text });
	}
	const every = Math.ceil(out.length / Math.max(1, Math.floor(plot.value / 56)));
	return out.filter((m, i) => i % every === 0 && m.x < width.value - 24);
});
const peak = computed(() => Math.max(1, ...props.people.map((w) => w.people)));
const barWidth = computed(() => Math.max(2, Math.min(24, (7 / span.value) * plot.value - 2)));
const barHeight = (w) => (w.people / peak.value) * (PEOPLE_HEIGHT - 6);

function onMove(e) {
	const left = box.value.getBoundingClientRect().left;
	const t = Math.min(1, Math.max(0, (e.clientX - left - LEFT) / plot.value));
	const d = addDays(props.from, Math.round(t * span.value));
	const planned = plannedAt(d);
	hover.value = {
		d,
		x: x(d),
		actual: actualAt(d),
		planned: planned === null ? null : Math.round(planned),
		week: props.people.find((w) => w.week === Math.floor(daysApart(props.from, d) / 7)),
	};
}
function onLeave(e) {
	if (e.pointerType === "mouse") hover.value = null;
}
// The same figures as a table: at the end of each month, and today.
const table = computed(() => {
	const ends = months.value.map((m) => addDays(m.d, -1)).filter((d) => d >= props.from);
	return [...ends, props.to].map((d) => ({
		d,
		actual: actualAt(d),
		planned: plannedAt(d) === null ? null : Math.round(plannedAt(d)),
	}));
});
</script>

<template>
	<!-- Time runs left to right in every language. -->
	<div dir="ltr">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-ink-600 mb-1">
			<span class="flex items-center gap-1.5">
				<svg width="18" height="4" aria-hidden="true">
					<path d="M0 2H18" class="stroke-brand-600" stroke-width="2" />
				</svg>
				{{ __("Done") }}
			</span>
			<span v-if="planPath" class="flex items-center gap-1.5">
				<svg width="18" height="4" aria-hidden="true">
					<path
						d="M0 2H18"
						class="stroke-ink-400"
						stroke-width="2"
						stroke-dasharray="4 3"
					/>
				</svg>
				{{ __("Planned, start to finish date") }}
			</span>
		</div>
		<div
			ref="box"
			class="relative"
			style="touch-action: pan-y"
			@pointerdown="onMove"
			@pointermove="onMove"
			@pointerleave="onLeave"
		>
			<svg
				:width="width"
				:height="HEIGHT + 20"
				role="img"
				:aria-label="__('Progress is {0}% on {1}', [actualAt(to), fmtDate(to)])"
			>
				<g v-for="p in [0, 50, 100]" :key="p" class="text-ink-500">
					<line
						:x1="LEFT"
						:x2="width - RIGHT"
						:y1="y(p)"
						:y2="y(p)"
						stroke="currentColor"
						stroke-opacity="0.25"
					/>
					<text
						:x="LEFT - 6"
						:y="y(p) + 4"
						text-anchor="end"
						fill="currentColor"
						font-size="11"
					>
						{{ p }}%
					</text>
				</g>
				<text
					v-for="m in months"
					:key="m.d"
					:x="m.x"
					:y="HEIGHT + 16"
					class="text-ink-500"
					fill="currentColor"
					font-size="11"
				>
					{{ m.text }}
				</text>
				<path
					:d="planPath"
					fill="none"
					class="stroke-ink-400"
					stroke-width="2"
					stroke-dasharray="4 3"
				/>
				<path
					:d="donePath"
					fill="none"
					class="stroke-brand-600"
					stroke-width="2"
					stroke-linejoin="round"
				/>
				<circle :cx="x(to)" :cy="y(actualAt(to))" r="4" class="fill-brand-600" />
				<line
					v-if="hover"
					:x1="hover.x"
					:x2="hover.x"
					:y1="TOP"
					:y2="HEIGHT"
					class="stroke-ink-400"
				/>
			</svg>
			<template v-if="people.length">
				<div class="text-[11px] text-ink-600 mt-2 mb-1">
					{{ __("People on site, average a day in each week (most: {0})", [peak]) }}
				</div>
				<svg
					:width="width"
					:height="PEOPLE_HEIGHT"
					role="img"
					:aria-label="__('People on site by week, up to {0} a day', [peak])"
				>
					<rect
						v-for="w in people"
						:key="w.week"
						:x="x(addDays(from, w.week * 7))"
						:width="barWidth"
						:y="PEOPLE_HEIGHT - barHeight(w)"
						:height="barHeight(w)"
						rx="2"
						:class="hover?.week === w ? 'fill-ink-600' : 'fill-ink-400'"
					/>
				</svg>
			</template>
			<div
				v-if="hover"
				class="absolute top-1 pointer-events-none bg-white border border-ink-200 rounded-md shadow-fp-lg px-2.5 py-1.5 text-xs text-ink-700 whitespace-nowrap"
				:style="
					hover.x > width / 2
						? { right: `${width - hover.x + 10}px` }
						: { left: `${hover.x + 10}px` }
				"
			>
				<div class="font-medium text-ink-900">{{ fmtDate(hover.d) }}</div>
				<div class="tabular-nums">
					{{ __("{0}% done", [hover.actual])
					}}<template v-if="hover.planned !== null"
						>, {{ __("{0}% planned", [hover.planned]) }}</template
					>
				</div>
				<div v-if="hover.week" class="tabular-nums">
					{{ __("{0} people a day that week", [hover.week.people]) }}
				</div>
			</div>
		</div>
		<details class="mt-2">
			<summary class="text-[11px] text-ink-500 cursor-pointer select-none">
				{{ __("Show as a table") }}
			</summary>
			<table class="mt-1 text-xs tabular-nums">
				<thead>
					<tr class="text-ink-500 text-start">
						<th class="font-medium pe-6 py-1 text-start">
							{{ __("At the end of") }}
						</th>
						<th class="font-medium pe-6 text-end">{{ __("Done") }}</th>
						<th class="font-medium text-end">{{ __("Planned") }}</th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="r in table" :key="r.d" class="text-ink-800 border-t border-ink-100">
						<td class="pe-6 py-1">{{ fmtDate(r.d) }}</td>
						<td class="pe-6 text-end">{{ r.actual }}%</td>
						<td class="text-end">
							{{ r.planned === null ? "—" : `${r.planned}%` }}
						</td>
					</tr>
				</tbody>
			</table>
		</details>
	</div>
</template>

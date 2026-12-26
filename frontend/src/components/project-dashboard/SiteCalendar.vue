<script setup>
// The site diary as a month. Each day shows its latest photo, how many people were there and what
// was recorded; amber is work that was due and not done or finished late, red is a blocker.
import { computed } from "vue";
import WorkspaceIcon from "@/components/WorkspaceIcon.vue";
import { dateLocale, fmtDate, LATN_DATE } from "@/utils/format";
import { addDays, isBlocked, isDelayed } from "@/utils/siteDiary";
import { __ } from "@/utils/translate";

const props = defineProps({
	days: { type: Array, required: true }, // the days shown (already filtered)
	month: { type: String, required: true }, // YYYY-MM
	firstMonth: { type: String, required: true },
	lastMonth: { type: String, required: true },
	selected: { type: String, default: "" },
});
const emit = defineEmits(["update:month", "update:selected"]);

const label = computed(() =>
	new Date(`${props.month}-01T00:00:00`).toLocaleDateString(dateLocale(), {
		...LATN_DATE,
		month: "long",
		year: "numeric",
	})
);
// Monday first. 1 January 2024 was a Monday.
const weekdays = Array.from({ length: 7 }, (_, i) =>
	new Date(2024, 0, 1 + i).toLocaleDateString(dateLocale(), { weekday: "short" })
);
const cells = computed(() => {
	const byDate = new Map(props.days.map((d) => [d.date, d]));
	const first = `${props.month}-01`;
	const lead = (new Date(`${first}T00:00:00`).getDay() + 6) % 7;
	const out = [];
	for (let i = 0; i < 42; i++) {
		const date = addDays(first, i - lead);
		const inMonth = date.startsWith(props.month);
		if (i >= 28 && i % 7 === 0 && !inMonth) break;
		const day = byDate.get(date) || null;
		out.push({
			date,
			inMonth,
			day,
			number: Number(date.slice(8)),
			photo: day?.moves.flatMap((m) => m.photos)[0] || null,
			blocked: !!day && isBlocked(day),
			late: !!day && isDelayed(day),
		});
	}
	return out;
});
const summary = computed(() => {
	const recorded = props.days.filter((d) => d.recorded).length;
	const updates = props.days.reduce((n, d) => n + d.moves.length, 0);
	return __("{0} days with records · {1} progress updates", [recorded, updates]);
});
function move(n) {
	const [year, month] = props.month.split("-").map(Number);
	const d = new Date(year, month - 1 + n, 1);
	emit("update:month", `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`);
}
function describe(c) {
	if (!c.day) return __("Nothing recorded");
	const out = [];
	if (c.day.labour) out.push(__("{0} people on site", [c.day.labour.total]));
	if (c.day.moves.length) out.push(__("{0} progress updates", [c.day.moves.length]));
	if (c.day.deliveries.length) out.push(__("{0} deliveries", [c.day.deliveries.length]));
	if (c.day.used.length) out.push(__("material used"));
	if (c.blocked) out.push(__("blocked work"));
	else if (c.late) out.push(__("work due or late"));
	return out.join(", ") || __("Plan dates only");
}
</script>

<template>
	<div data-test="site-calendar">
		<div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 mb-2">
			<div class="flex items-center gap-1">
				<button
					type="button"
					class="w-10 h-10 sm:w-8 sm:h-8 rounded-md border border-ink-200 bg-white text-ink-700 hover:bg-ink-50 disabled:text-ink-300"
					:disabled="month <= firstMonth"
					:aria-label="__('Previous month')"
					@click="move(-1)"
				>
					<span class="bidi-arrow">&#8249;</span>
				</button>
				<div class="w-36 text-center text-sm font-semibold text-ink-900">{{ label }}</div>
				<button
					type="button"
					class="w-10 h-10 sm:w-8 sm:h-8 rounded-md border border-ink-200 bg-white text-ink-700 hover:bg-ink-50 disabled:text-ink-300"
					:disabled="month >= lastMonth"
					:aria-label="__('Next month')"
					@click="move(1)"
				>
					<span class="bidi-arrow">&#8250;</span>
				</button>
			</div>
			<div class="text-xs text-ink-500">{{ summary }}</div>
		</div>
		<div class="grid grid-cols-7 text-[11px] text-ink-500 mb-1">
			<div v-for="w in weekdays" :key="w" class="px-1.5 truncate">{{ w }}</div>
		</div>
		<div class="grid grid-cols-7 gap-1">
			<button
				v-for="c in cells"
				:key="c.date"
				type="button"
				:data-test="`calendar-${c.date}`"
				class="relative h-14 sm:h-24 rounded-md border text-start overflow-hidden"
				:class="[
					c.date === selected
						? 'border-brand-600 ring-2 ring-brand-600'
						: 'border-ink-200',
					c.day ? 'bg-white hover:border-ink-400' : 'bg-ink-50',
					c.inMonth ? '' : 'invisible',
				]"
				:disabled="!c.day"
				:title="describe(c)"
				:aria-label="`${fmtDate(c.date)}: ${describe(c)}`"
				@click="emit('update:selected', c.date)"
			>
				<template v-if="c.photo">
					<img
						:src="c.photo.file_url"
						alt=""
						loading="lazy"
						class="absolute inset-0 w-full h-full object-cover"
					/>
					<span class="absolute inset-0 site-photo-shade"></span>
				</template>
				<span
					class="absolute top-1 start-1.5 text-xs font-medium tabular-nums"
					:class="c.photo ? 'text-white' : c.day ? 'text-ink-900' : 'text-ink-400'"
					>{{ c.number }}</span
				>
				<span
					v-if="c.blocked || c.late"
					class="absolute top-1.5 end-1.5 w-2.5 h-2.5 rounded-full border-2 border-white"
					:class="c.blocked ? 'bg-danger-600' : 'bg-warning-500'"
				></span>
				<span
					v-if="c.day"
					class="absolute bottom-1 start-1.5 end-1.5 flex items-center gap-2 text-[11px] tabular-nums"
					:class="c.photo ? 'text-white' : 'text-ink-600'"
				>
					<span v-if="c.day.labour" class="flex items-center gap-0.5"
						><WorkspaceIcon slug="users-round" :size="11" />{{
							c.day.labour.total
						}}</span
					>
					<span v-if="c.day.moves.length" class="hidden sm:flex items-center gap-0.5"
						><WorkspaceIcon slug="chart-line" :size="11" />{{
							c.day.moves.length
						}}</span
					>
					<WorkspaceIcon
						v-if="c.day.deliveries.length"
						slug="procurement"
						:size="11"
						class="hidden sm:block"
					/>
					<WorkspaceIcon
						v-if="c.day.used.length"
						slug="stock"
						:size="11"
						class="hidden sm:block"
					/>
				</span>
			</button>
		</div>
		<div class="flex flex-wrap items-center gap-x-4 gap-y-1 mt-2 text-[11px] text-ink-500">
			<span class="flex items-center gap-1"
				><WorkspaceIcon slug="users-round" :size="11" />{{ __("People on site") }}</span
			>
			<span class="hidden sm:flex items-center gap-1"
				><WorkspaceIcon slug="chart-line" :size="11" />{{ __("Progress updates") }}</span
			>
			<span class="hidden sm:flex items-center gap-1"
				><WorkspaceIcon slug="procurement" :size="11" />{{ __("Delivery") }}</span
			>
			<span class="hidden sm:flex items-center gap-1"
				><WorkspaceIcon slug="stock" :size="11" />{{ __("Material used") }}</span
			>
			<span class="flex items-center gap-1"
				><span class="w-2 h-2 rounded-full bg-warning-500"></span
				>{{ __("Due or late") }}</span
			>
			<span class="flex items-center gap-1"
				><span class="w-2 h-2 rounded-full bg-danger-600"></span>{{ __("Blocked") }}</span
			>
		</div>
	</div>
</template>

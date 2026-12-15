<script setup>
// One My Work section (prototype V3, S479-S481): a heading with its count, then at most three rows
// until asked for more. A row is { key, title, sub, tone, primary, date, action: { label, to } }
// from api.my_work; its button opens the place where the work is done. Urgent rows get a coloured
// dot, the rest stay quiet: no icon tiles.
//
//   <MyWorkList :title="__('Needs you')" :rows="needs" dismissible @dismiss="hide" />
//   <MyWorkList :title="__('Coming up')" :rows="ahead" dated />
//   <MyWorkList :title="__('Keep an eye on')" :rows="watch" collapsible />
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import { __, currentLang } from "@/utils/translate";
import { LATN_DATE } from "@/utils/format";

const props = defineProps({
	title: { type: String, required: true },
	rows: { type: Array, default: () => [] },
	limit: { type: Number, default: 3 },
	// A dated list (Coming up) shows each row's day in front of it.
	dated: { type: Boolean, default: false },
	// Folded under its heading until opened (Keep an eye on).
	collapsible: { type: Boolean, default: false },
	// Each row can be cleared from My Work (kept per person by the page).
	dismissible: { type: Boolean, default: false },
	emptyText: { type: String, default: "" },
	// Shown in place of the list while it loads.
	loading: { type: Boolean, default: false },
});
const emit = defineEmits(["dismiss"]);

const open = ref(!props.collapsible);
const expanded = ref(false);
const shown = computed(() => (expanded.value ? props.rows : props.rows.slice(0, props.limit)));
const more = computed(() => props.rows.length - props.limit);

const DOT = { warning: "bg-warning-500", danger: "bg-danger-500" };
function dayLabel(iso) {
	if (!iso) return "";
	const d = new Date(`${String(iso).slice(0, 10)}T00:00:00`);
	return d.toLocaleDateString(currentLang() || undefined, {
		...LATN_DATE,
		weekday: "short",
		day: "numeric",
		month: "short",
	});
}
</script>

<template>
	<section v-if="rows.length || emptyText || loading" class="mt-6" data-test="my-work-section">
		<component
			:is="collapsible ? 'button' : 'div'"
			:type="collapsible ? 'button' : undefined"
			class="flex items-center gap-2 mb-2"
			:class="collapsible ? 'group' : ''"
			:aria-expanded="collapsible ? open : undefined"
			@click="collapsible && (open = !open)"
		>
			<svg
				v-if="collapsible"
				class="w-3 h-3 text-ink-400 transition-transform"
				:class="open ? '' : '-rotate-90 rtl:rotate-90'"
				viewBox="0 0 24 24"
				fill="none"
				stroke="currentColor"
				stroke-width="2.5"
				stroke-linecap="round"
				stroke-linejoin="round"
				aria-hidden="true"
			>
				<polyline points="6 9 12 15 18 9" />
			</svg>
			<h2 class="text-sm font-semibold text-ink-700 group-hover:text-ink-900">
				{{ title }}
			</h2>
			<span
				class="text-[11px] tabular-nums px-1.5 rounded-full bg-ink-100 text-ink-600"
				data-test="my-work-section-count"
				>{{ rows.length }}</span
			>
		</component>

		<template v-if="open">
			<div
				v-if="loading"
				class="bg-white border border-ink-200 rounded-lg p-5 space-y-2"
				aria-busy="true"
			>
				<div class="h-3 w-2/3 rounded bg-ink-100 animate-pulse"></div>
				<div class="h-3 w-1/2 rounded bg-ink-100 animate-pulse"></div>
			</div>
			<div
				v-else-if="!rows.length"
				class="bg-white border border-ink-200 rounded-lg p-5 text-sm text-ink-600 flex items-center gap-3"
			>
				<slot name="empty">{{ emptyText }}</slot>
			</div>
			<div
				v-else
				class="bg-white border border-ink-200 rounded-lg divide-y divide-ink-100 overflow-hidden"
			>
				<div
					v-for="r in shown"
					:key="r.key"
					class="group flex gap-3 px-4 py-3"
					:class="dated ? 'items-start' : 'items-center'"
					data-test="my-work-row"
				>
					<span
						v-if="dated"
						class="w-16 shrink-0 text-[11px] text-ink-500 leading-tight pt-0.5"
						>{{ dayLabel(r.date) }}</span
					>
					<span
						v-else
						class="w-1.5 h-1.5 rounded-full shrink-0"
						:class="DOT[r.tone] || 'bg-ink-300'"
						aria-hidden="true"
					></span>
					<div class="min-w-0 flex-1">
						<div class="text-sm font-medium text-ink-900">{{ r.title }}</div>
						<div v-if="r.sub" class="text-xs text-ink-500 mt-0.5 truncate">
							{{ r.sub }}
						</div>
					</div>
					<RouterLink
						v-if="r.action"
						:to="r.action.to"
						class="shrink-0 px-3 py-1.5 rounded-md text-xs font-medium whitespace-nowrap"
						:class="
							r.primary
								? 'bg-brand-700 text-white hover:bg-brand-800'
								: 'border border-ink-200 text-ink-800 hover:bg-ink-50'
						"
						>{{ r.action.label }}</RouterLink
					>
					<button
						v-if="dismissible"
						type="button"
						class="shrink-0 p-1.5 text-ink-400 hover:text-ink-700 rounded sm:opacity-0 sm:group-hover:opacity-100 focus:opacity-100"
						:title="__('Clear this from My Work')"
						:aria-label="__('Clear')"
						@click="emit('dismiss', r)"
					>
						<svg
							class="w-3.5 h-3.5"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="2.2"
							stroke-linecap="round"
							aria-hidden="true"
						>
							<path d="M18 6 6 18M6 6l12 12" />
						</svg>
					</button>
				</div>
				<button
					v-if="more > 0"
					type="button"
					class="w-full px-4 py-2.5 text-xs font-medium text-ink-600 hover:bg-ink-50 text-start"
					@click="expanded = !expanded"
				>
					{{ expanded ? __("Show fewer") : __("Show {0} more", [more]) }}
				</button>
			</div>
		</template>
	</section>
</template>

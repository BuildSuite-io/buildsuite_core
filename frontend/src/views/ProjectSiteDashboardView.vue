<script setup>
// The project at a glance, for the Director and the Project Manager (prototype S535, S536).
//
// In tabs: Overview (where it stands, beside the latest photos), Progress (against the plan, and
// all that needs attention), Site diary (every day as it happened), Calendar (the same days by
// month) and Photos. The tabs, and the diary's filters under them, stay on screen while the page
// scrolls. The figures are the server's (api/site_dashboard); each tab reads its own.
import { computed, nextTick, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import AttachmentLightbox from "@/components/AttachmentLightbox.vue";
import AttentionList from "@/components/project-dashboard/AttentionList.vue";
import ProgressTrend from "@/components/project-dashboard/ProgressTrend.vue";
import SiteCalendar from "@/components/project-dashboard/SiteCalendar.vue";
import SiteDay from "@/components/project-dashboard/SiteDay.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import WorkspaceIcon from "@/components/WorkspaceIcon.vue";
import { usePageTitle } from "@/composables/usePageTitle";
import {
	getSiteCalendar,
	getSiteDashboard,
	getSiteDiary,
	getSitePhotos,
} from "@/data/siteDashboardApi";
import { dateLocale, fmtDate } from "@/utils/format";
import {
	ago,
	asLightboxItem,
	countDays,
	DIARY_FILTERS,
	isBlocked,
	isDelayed,
} from "@/utils/siteDiary";
import { __ } from "@/utils/translate";

const props = defineProps({ id: { type: String, required: true } });
const route = useRoute();
const router = useRouter();

const TABS = [
	{ key: "overview", label: "Overview" },
	{ key: "progress", label: "Progress" },
	{ key: "diary", label: "Site diary" },
	{ key: "calendar", label: "Calendar" },
	{ key: "photos", label: "Photos" },
];
const pick = (list, value, fallback) => (list.some((x) => x.key === value) ? value : fallback);
const tab = ref(pick(TABS, route.query.tab, "overview"));
const kind = ref(pick(DIARY_FILTERS, route.query.show, ""));
const part = ref(typeof route.query.part === "string" ? route.query.part : "");

// ---- the figures
const data = ref(null);
const error = ref("");
let loadNo = 0;
async function load() {
	const no = ++loadNo;
	error.value = "";
	try {
		const res = await getSiteDashboard(props.id, part.value);
		if (no === loadNo) data.value = res;
	} catch (err) {
		if (no === loadNo) error.value = err.message;
	}
}
usePageTitle(computed(() => data.value?.project.project_name || ""));

const projectNames = computed(() =>
	part.value || !data.value?.parts.length
		? {}
		: Object.fromEntries(data.value.parts.map((p) => [p.name, p.project_name]))
);
const pos = computed(() => data.value?.position || {});
const done = computed(() => data.value?.status === "Completed" || pos.value.actual >= 100);
const verdict = computed(() => {
	if (done.value) return { text: __("Completed"), tone: "text-success-700" };
	if (!pos.value.has_plan)
		return { text: __("No plan dates to compare with"), tone: "text-ink-600" };
	if (pos.value.slip_days > 0)
		return {
			text: __("About {0} behind plan", [countDays(pos.value.slip_days)]),
			tone: "text-danger-700",
		};
	return { text: __("On or ahead of plan"), tone: "text-success-700" };
});
const finishLine = computed(() => {
	const left = pos.value.days_left;
	if (!data.value?.end || done.value || left === null || left === undefined) return "";
	const end = fmtDate(data.value.end);
	return left >= 0
		? __("{0} left, due {1}", [countDays(left), end])
		: __("Was due {0}, {1} ago", [end, countDays(-left)]);
});
const hero = computed(() => data.value?.photos || []);

const lightbox = ref(null);
const openPhotos = (list, index) => {
	lightbox.value = { items: list.map(asLightboxItem), index };
};

// ---- the diary: a page at a time
const PAGE = 8;
const diary = ref(null);
const diaryLoading = ref(false);
let diaryNo = 0;
async function loadDiary(more = false) {
	const no = ++diaryNo;
	diaryLoading.value = true;
	try {
		const from = more ? diary.value.days.length : 0;
		const res = await getSiteDiary(props.id, part.value, kind.value, from, PAGE);
		if (no !== diaryNo) return;
		diary.value = {
			days: more ? [...diary.value.days, ...res.days] : res.days,
			total: res.total,
		};
	} catch (err) {
		if (no === diaryNo) error.value = err.message;
	} finally {
		if (no === diaryNo) diaryLoading.value = false;
	}
}
const weekday = (iso) =>
	new Date(`${iso}T00:00:00`).toLocaleDateString(dateLocale(), { weekday: "long" });

// ---- the calendar: a month at a time
const calendar = ref(null);
const selected = ref("");
let calendarNo = 0;
async function loadCalendar(month = "") {
	const no = ++calendarNo;
	try {
		const res = await getSiteCalendar(props.id, part.value, month);
		if (no !== calendarNo) return;
		calendar.value = res;
		selected.value = shownDays.value.find((d) => d.recorded)?.date || "";
	} catch (err) {
		if (no === calendarNo) error.value = err.message;
	}
}
const HAS = {
	progress: (d) => d.moves.length,
	labour: (d) => d.labour,
	purchases: (d) => d.deliveries.length + d.orders.length,
	used: (d) => d.used.length + d.machines.length,
	delays: (d) => isBlocked(d) || isDelayed(d),
};
const shownDays = computed(() =>
	(calendar.value?.days || []).filter((d) => !kind.value || HAS[kind.value](d))
);
const selectedDay = computed(() => shownDays.value.find((d) => d.date === selected.value));
// On a phone the picked day is under the calendar: bring its top into view, moving no further, so
// the calendar stays on screen.
const dayEl = ref(null);
function pickDay(date) {
	selected.value = date;
	nextTick(() => {
		const r = dayEl.value?.getBoundingClientRect();
		if (!r || window.innerWidth >= 1024) return;
		const by =
			Math.min(r.height, window.innerHeight * 0.45) - (window.innerHeight - r.top) + 16;
		if (by > 0) window.scrollBy({ top: by, behavior: "smooth" });
	});
}

// ---- the photos: a page at a time
const PHOTO_PAGE = 24;
const photos = ref(null);
let photosNo = 0;
async function loadPhotos(more = false) {
	const no = ++photosNo;
	try {
		const from = more ? photos.value.photos.length : 0;
		const res = await getSitePhotos(props.id, part.value, from, PHOTO_PAGE);
		if (no !== photosNo) return;
		photos.value = {
			photos: more ? [...photos.value.photos, ...res.photos] : res.photos,
			total: res.total,
		};
	} catch (err) {
		if (no === photosNo) error.value = err.message;
	}
}

// Read what the open tab needs, once.
function loadTab() {
	if (tab.value === "diary" && !diary.value) loadDiary();
	if (tab.value === "calendar" && !calendar.value) loadCalendar();
	if (tab.value === "photos" && !photos.value) loadPhotos();
}
watch(
	[() => props.id, part],
	([id], [oldId]) => {
		if (oldId && id !== oldId) part.value = "";
		diary.value = calendar.value = photos.value = null;
		load();
		loadTab();
	},
	{ immediate: true }
);

// ---- moving about
const tabEls = {};
const mark = ref(null);
const TOP_BAR = 48;
// A new tab or filter starts at its own top, just under the bar. A page not yet scrolled past the
// bar does not move (the route keeps its scroll: meta.keepScroll).
function toStart() {
	nextTick(() => {
		if (!mark.value) return;
		const top = window.scrollY + mark.value.getBoundingClientRect().top - TOP_BAR;
		if (window.scrollY > top) window.scrollTo({ top });
	});
}
function openTab(key) {
	tab.value = key;
	loadTab();
	toStart();
	nextTick(() =>
		tabEls[key]?.scrollIntoView({ block: "nearest", inline: "center", behavior: "auto" })
	);
}
function onTabKey(e) {
	const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
	if (!by) return;
	const step = document.documentElement.dir === "rtl" ? -by : by;
	const i = TABS.findIndex((t) => t.key === tab.value);
	const next = TABS[(i + step + TABS.length) % TABS.length].key;
	openTab(next);
	nextTick(() => tabEls[next]?.focus({ preventScroll: true }));
}
function pickKind(key) {
	kind.value = key;
	diary.value = null;
	if (tab.value === "diary") loadDiary();
	if (!selectedDay.value) selected.value = shownDays.value.find((d) => d.recorded)?.date || "";
	toStart();
}
watch([part, tab, kind], () => {
	router.replace({
		query: {
			...(part.value && { part: part.value }),
			...(tab.value !== "overview" && { tab: tab.value }),
			...(kind.value && { show: kind.value }),
		},
	});
});
</script>

<template>
	<div class="px-4 sm:px-6 py-4 max-w-[1400px] mx-auto" data-test="project-dashboard">
		<div v-if="error" class="py-12 text-center text-sm text-ink-600">
			{{ error }}
			<div class="mt-2">
				<RouterLink :to="`/projects/${id}`" class="desk-link">{{
					__("Back to project")
				}}</RouterLink>
			</div>
		</div>
		<div v-else-if="!data" class="py-12 text-center text-sm text-ink-500">
			{{ __("Loading…") }}
		</div>

		<template v-else>
			<!-- ===== Title ===== -->
			<header class="flex flex-col sm:flex-row sm:items-start justify-between gap-3 mb-2">
				<div class="min-w-0">
					<RouterLink
						:to="`/projects/${id}`"
						class="text-xs text-ink-500 hover:text-ink-900"
						><span class="bidi-arrow">←</span> {{ __("Back to project") }}</RouterLink
					>
					<div class="flex items-center gap-2 mt-1 flex-wrap">
						<h1 class="text-xl font-semibold text-ink-900">
							{{ data.project.project_name }}
						</h1>
						<StatusBadge :status="data.project.status" />
					</div>
				</div>
				<!-- On a phone Schedule and Progress report are left to the project page: the
				     status comes first. -->
				<div class="flex items-center gap-2 flex-wrap">
					<select
						v-if="data.parts.length"
						v-model="part"
						:aria-label="__('Part of the project')"
						data-test="dashboard-part"
						class="w-full sm:w-auto text-sm sm:text-xs ps-2.5 pe-7 py-2 sm:py-1.5 border border-ink-200 rounded-md bg-white text-ink-800"
					>
						<option value="">{{ __("Whole project") }}</option>
						<option v-for="p in data.parts" :key="p.name" :value="p.name">
							{{ p.project_name }}
						</option>
					</select>
					<RouterLink
						:to="`/schedule?project=${id}`"
						class="hidden sm:block text-xs px-3 py-1.5 border border-ink-200 rounded-md bg-white text-ink-700 hover:bg-ink-50"
						>{{ __("Schedule") }}</RouterLink
					>
					<RouterLink
						:to="`/projects/${id}/progress-report`"
						class="hidden sm:block text-xs px-3 py-1.5 border border-ink-200 rounded-md bg-white text-ink-700 hover:bg-ink-50"
						>{{ __("Progress report") }}</RouterLink
					>
				</div>
			</header>

			<!-- ===== Tabs, and the diary's filters: both stay on screen ===== -->
			<div ref="mark"></div>
			<div
				class="sticky top-12 z-10 -mx-4 sm:-mx-6 px-4 sm:px-6 bg-white border-b border-ink-200 mb-4"
				data-test="dashboard-bar"
			>
				<div
					class="flex overflow-x-auto scrollbar-none"
					role="tablist"
					:aria-label="__('Dashboard')"
					@keydown="onTabKey"
				>
					<button
						v-for="t in TABS"
						:id="`tab-${t.key}`"
						:key="t.key"
						:ref="(el) => (tabEls[t.key] = el)"
						type="button"
						role="tab"
						:aria-selected="tab === t.key"
						aria-controls="dashboard-panel"
						:tabindex="tab === t.key ? 0 : -1"
						class="px-3 py-3 sm:py-2.5 text-sm whitespace-nowrap border-b-2 focus-visible:outline-none focus-visible:bg-brand-50"
						:class="
							tab === t.key
								? 'border-brand-600 text-brand-700 font-medium'
								: 'border-transparent text-ink-600 hover:text-ink-900'
						"
						@click="openTab(t.key)"
					>
						{{ __(t.label)
						}}<span
							v-if="t.key === 'photos' && data.photo_count"
							class="ms-1 text-ink-500 font-normal tabular-nums"
							>{{ data.photo_count }}</span
						>
					</button>
				</div>
				<div
					v-if="tab === 'diary' || tab === 'calendar'"
					class="flex gap-1.5 overflow-x-auto scrollbar-none py-2.5 -mx-4 px-4 sm:mx-0 sm:px-0"
					role="group"
					:aria-label="__('Show')"
				>
					<button
						v-for="k in DIARY_FILTERS"
						:key="k.key"
						type="button"
						:data-test="`diary-filter-${k.key || 'all'}`"
						class="text-xs px-3 py-2 sm:py-1 rounded-full border whitespace-nowrap shrink-0"
						:aria-pressed="kind === k.key"
						:class="
							kind === k.key
								? 'bg-brand-50 border-brand-600 text-brand-700 font-medium'
								: 'bg-white border-ink-200 text-ink-700 hover:bg-ink-50'
						"
						@click="pickKind(k.key)"
					>
						{{ __(k.label) }}
					</button>
				</div>
			</div>

			<div
				id="dashboard-panel"
				role="tabpanel"
				:aria-labelledby="`tab-${tab}`"
				class="min-h-[60vh]"
			>
				<!-- ===== Overview ===== -->
				<template v-if="tab === 'overview'">
					<section class="flex flex-col-reverse lg:grid lg:grid-cols-5 gap-4 mb-6">
						<div class="lg:col-span-3">
							<div v-if="hero.length" class="grid grid-cols-4 gap-2">
								<button
									v-for="(p, i) in hero"
									:key="p.name"
									type="button"
									class="relative overflow-hidden bg-ink-100 text-start"
									:class="i ? 'rounded-md' : 'col-span-4 rounded-lg'"
									:title="`${p.caption}, ${fmtDate(p.taken_on)}`"
									@click="openPhotos(hero, i)"
								>
									<img
										:src="p.file_url"
										:alt="p.caption"
										class="w-full object-cover"
										:class="
											i ? 'h-16 sm:h-24 hover:opacity-90' : 'h-56 sm:h-80'
										"
									/>
									<span
										v-if="!i"
										class="absolute inset-x-0 bottom-0 px-4 pt-10 pb-3 text-white site-photo-caption"
									>
										<span class="block text-sm font-medium">{{
											p.caption
										}}</span>
										<span class="block text-xs opacity-90"
											>{{ fmtDate(p.taken_on) }},
											{{ ago(p.taken_on, data.as_of) }} ·
											{{ __("{0}% done", [Math.round(p.progress)]) }}</span
										>
									</span>
									<span
										v-else
										class="absolute bottom-0 inset-x-0 px-1.5 py-0.5 text-[11px] text-white truncate bg-black/60"
										>{{ fmtDate(p.taken_on) }}</span
									>
								</button>
							</div>
							<div
								v-else
								class="h-full min-h-[14rem] rounded-lg border border-dashed border-ink-200 flex flex-col items-center justify-center text-center px-6 text-sm text-ink-500"
							>
								<WorkspaceIcon
									slug="camera"
									:size="26"
									class="text-ink-300 mb-2"
								/>
								{{
									__(
										"No site photos yet. Photos added to a task's progress update show here."
									)
								}}
							</div>
						</div>

						<div
							class="lg:col-span-2 bg-white border border-ink-200 rounded-lg p-4 sm:p-5 flex flex-col gap-5"
							data-test="status-now"
						>
							<div>
								<div class="flex items-end justify-between gap-3">
									<div
										class="text-5xl font-semibold text-ink-900 tabular-nums leading-none"
									>
										{{ Math.round(pos.actual) }}<span class="text-2xl">%</span>
									</div>
									<div class="text-end">
										<div class="text-sm font-medium" :class="verdict.tone">
											{{ verdict.text }}
										</div>
										<div class="text-xs text-ink-500">{{ finishLine }}</div>
									</div>
								</div>
								<div class="relative h-2.5 bg-ink-100 rounded-full mt-4">
									<div
										class="h-full rounded-full bg-brand-600"
										:style="{ width: `${Math.min(100, pos.actual)}%` }"
									></div>
									<div
										v-if="pos.has_plan && !done"
										class="absolute -top-1 -bottom-1 w-0.5 -ms-px bg-current text-ink-900"
										:style="{
											insetInlineStart: `${Math.min(100, pos.expected)}%`,
										}"
									></div>
								</div>
								<div
									v-if="pos.has_plan && !done"
									class="text-[11px] text-ink-500 mt-1.5"
								>
									{{
										__("The mark is where the plan says it should be: {0}%", [
											Math.round(pos.expected),
										])
									}}
								</div>
							</div>

							<div v-if="data.stages.length">
								<h2 class="text-xs font-medium text-ink-500 mb-1.5">
									{{ __("Stages under way") }}
								</h2>
								<ul class="space-y-1.5">
									<li
										v-for="s in data.stages.slice(0, 4)"
										:key="s.name"
										class="flex items-baseline justify-between gap-3 text-sm"
									>
										<span class="text-ink-900 min-w-0 truncate">{{
											s.stage_name
										}}</span>
										<span class="text-xs text-ink-500 tabular-nums shrink-0"
											><template v-if="s.pct !== null"
												>{{ s.pct }}%,
											</template>
											{{ __("until {0}", [fmtDate(s.planned_end)]) }}</span
										>
									</li>
								</ul>
							</div>

							<div v-if="data.latest">
								<h2 class="text-xs font-medium text-ink-500 mb-1">
									{{
										__("Latest from site, {0}", [
											ago(data.latest.date, data.as_of),
										])
									}}
								</h2>
								<p class="text-sm text-ink-800 leading-relaxed line-clamp-3">
									<RouterLink
										:to="`/tasks/${data.latest.task}`"
										class="font-medium text-ink-900 hover:underline"
										>{{ data.latest.subject }}</RouterLink
									>: {{ data.latest.narrative }}
								</p>
							</div>

							<div class="mt-auto border-t border-ink-100 pt-4">
								<h2 class="text-xs font-medium text-ink-500 mb-1.5">
									{{ __("Last 7 days") }}
								</h2>
								<dl
									v-if="data.last_week.days"
									class="grid grid-cols-2 gap-x-4 gap-y-1.5 text-sm"
								>
									<div
										v-for="[label, value] in [
											['Progress updates', data.last_week.updates],
											['People a day', data.last_week.people ?? '—'],
											['Deliveries', data.last_week.deliveries],
											['Material issues', data.last_week.issues],
										]"
										:key="label"
										class="flex justify-between gap-2"
									>
										<dt class="text-ink-600">{{ __(label) }}</dt>
										<dd class="font-medium text-ink-900 tabular-nums">
											{{ value }}
										</dd>
									</div>
								</dl>
								<p v-if="!data.last_record" class="text-sm text-ink-600">
									{{ __("Nothing has been recorded on this site yet.") }}
								</p>
								<p
									v-else
									class="text-xs mt-2"
									:class="
										data.last_week.days || done
											? 'text-ink-500'
											: 'text-danger-700'
									"
								>
									{{
										__("Last site record: {0}, {1}", [
											fmtDate(data.last_record),
											ago(data.last_record, data.as_of),
										])
									}}
								</p>
							</div>
						</div>
					</section>

					<section>
						<div class="flex items-baseline justify-between gap-3 mb-2">
							<h2 class="text-base font-semibold text-ink-900">
								{{ __("Needs attention")
								}}<span
									v-if="data.attention.length"
									class="text-ink-500 font-normal"
								>
									({{ data.attention.length }})</span
								>
							</h2>
							<button
								v-if="data.attention.length > 3"
								type="button"
								class="text-sm text-brand-700 hover:underline py-1"
								@click="openTab('progress')"
							>
								{{ __("See all") }}
							</button>
						</div>
						<AttentionList
							:items="data.attention.slice(0, 3)"
							:as-of="data.as_of"
							columns
						/>
					</section>
				</template>

				<!-- ===== Progress against the plan, and everything that is late ===== -->
				<section
					v-else-if="tab === 'progress'"
					class="grid grid-cols-1 lg:grid-cols-5 gap-x-8 gap-y-6"
				>
					<div class="lg:col-span-3 min-w-0">
						<h2 class="text-base font-semibold text-ink-900">
							{{ __("Progress against the plan") }}
						</h2>
						<p class="text-sm mb-3" :class="verdict.tone">
							{{ __("{0}% done", [Math.round(pos.actual)])
							}}<template v-if="pos.has_plan && !done"
								>, {{ __("{0}% planned", [Math.round(pos.expected)]) }}</template
							>. {{ verdict.text }}
						</p>
						<ProgressTrend
							v-if="data.history.length"
							:history="data.history"
							:people="data.people"
							:from="data.chart_start"
							:to="data.as_of"
							:plan-start="data.start || ''"
							:plan-end="data.end || ''"
						/>
						<p v-else class="text-sm text-ink-600">
							{{ __("This project has no tasks to measure.") }}
						</p>
					</div>
					<div class="lg:col-span-2">
						<h2 class="text-base font-semibold text-ink-900 mb-2">
							{{ __("Needs attention")
							}}<span v-if="data.attention.length" class="text-ink-500 font-normal">
								({{ data.attention.length }})</span
							>
						</h2>
						<AttentionList :items="data.attention" :as-of="data.as_of" />
					</div>
				</section>

				<!-- ===== Site diary: newest first ===== -->
				<section v-else-if="tab === 'diary'">
					<p v-if="!diary" class="text-sm text-ink-500 py-6">{{ __("Loading…") }}</p>
					<p v-else-if="!diary.total" class="text-sm text-ink-600 py-6">
						{{
							kind
								? __("Nothing of this kind has been recorded yet.")
								: __("Nothing has been recorded yet.")
						}}
					</p>
					<template v-else>
						<ol data-test="site-diary">
							<li v-for="d in diary.days" :key="d.date">
								<div class="sm:grid sm:grid-cols-[7.5rem_1fr]">
									<div class="hidden sm:block pt-3.5 pe-3 text-end">
										<div
											class="text-sm font-semibold text-ink-900 leading-tight"
										>
											{{ fmtDate(d.date) }}
										</div>
										<div class="text-[11px] text-ink-500">
											{{ weekday(d.date) }}
										</div>
									</div>
									<div
										class="relative border-s-2 border-ink-200 ms-1.5 sm:ms-0 ps-4 sm:ps-5 pb-5 min-w-0"
									>
										<span
											class="absolute -start-[7px] top-1 sm:top-[1.1rem] w-3 h-3 rounded-full border-2 border-white"
											:class="
												isBlocked(d)
													? 'bg-danger-600'
													: isDelayed(d)
													? 'bg-warning-500'
													: d.recorded
													? 'bg-brand-600'
													: 'bg-ink-300'
											"
										></span>
										<div
											class="sm:hidden text-sm font-semibold text-ink-900 mb-2"
										>
											{{ fmtDate(d.date) }}
											<span class="font-normal text-ink-500">{{
												weekday(d.date)
											}}</span>
										</div>
										<div
											class="bg-white border border-ink-200 rounded-lg p-3.5 sm:p-4"
										>
											<div
												v-if="!d.recorded"
												class="text-xs text-ink-500 mb-2"
											>
												{{ __("Nothing recorded on site") }}
											</div>
											<SiteDay
												:day="d"
												:kind="kind"
												:project-names="projectNames"
												wide
												@photo="(p) => (lightbox = p)"
											/>
										</div>
									</div>
								</div>
								<div
									v-if="!kind && d.gap_before >= 3"
									class="sm:grid sm:grid-cols-[7.5rem_1fr]"
								>
									<span class="hidden sm:block"></span>
									<div
										class="border-s-2 border-dashed border-ink-300 ms-1.5 sm:ms-0 ps-4 sm:ps-5 pb-5 text-xs text-ink-500"
									>
										{{ __("{0} days with no site record", [d.gap_before]) }}
									</div>
								</div>
							</li>
						</ol>
						<button
							v-if="diary.total > diary.days.length"
							type="button"
							data-test="diary-earlier"
							class="w-full sm:w-auto sm:ms-[7.5rem] text-sm px-4 py-3 sm:py-2 border border-ink-200 rounded-md bg-white text-ink-800 hover:bg-ink-50 disabled:text-ink-400"
							:disabled="diaryLoading"
							@click="loadDiary(true)"
						>
							{{
								__("Show earlier days ({0} more)", [
									diary.total - diary.days.length,
								])
							}}
						</button>
					</template>
				</section>

				<!-- ===== Calendar, with the picked day beside it ===== -->
				<section v-else-if="tab === 'calendar'">
					<p v-if="!calendar" class="text-sm text-ink-500 py-6">{{ __("Loading…") }}</p>
					<div v-else class="grid grid-cols-1 lg:grid-cols-5 gap-5">
						<div class="lg:col-span-3">
							<SiteCalendar
								:month="calendar.month"
								:first-month="calendar.first_month"
								:last-month="calendar.last_month"
								:selected="selected"
								:days="shownDays"
								@update:month="loadCalendar"
								@update:selected="pickDay"
							/>
						</div>
						<div ref="dayEl" class="lg:col-span-2" data-test="picked-day">
							<div
								v-if="selectedDay"
								class="bg-white border border-ink-200 rounded-lg p-4 lg:sticky lg:top-40 lg:max-h-[calc(100dvh-11rem)] lg:overflow-y-auto"
							>
								<h3 class="text-sm font-semibold text-ink-900">
									{{ weekday(selectedDay.date) }},
									{{ fmtDate(selectedDay.date) }}
								</h3>
								<div class="text-xs text-ink-500 mb-3">
									{{
										selectedDay.recorded
											? ago(selectedDay.date, data.as_of)
											: __("Nothing recorded on site")
									}}
								</div>
								<SiteDay
									:key="selectedDay.date"
									:day="selectedDay"
									:kind="kind"
									:project-names="projectNames"
									@photo="(p) => (lightbox = p)"
								/>
							</div>
							<p v-else class="text-sm text-ink-600">
								{{
									shownDays.length
										? __("Pick a day to see what happened.")
										: __("Nothing recorded in this month.")
								}}
							</p>
						</div>
					</div>
				</section>

				<!-- ===== Photos: newest first ===== -->
				<section v-else>
					<p v-if="!photos" class="text-sm text-ink-500 py-6">{{ __("Loading…") }}</p>
					<p v-else-if="!photos.total" class="text-sm text-ink-600 py-6">
						{{
							__(
								"No site photos yet. Photos added to a task's progress update show here."
							)
						}}
					</p>
					<template v-else>
						<div
							class="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-2 sm:gap-3"
							data-test="site-photos"
						>
							<button
								v-for="(p, i) in photos.photos"
								:key="p.name"
								type="button"
								class="text-start rounded-lg overflow-hidden border border-ink-200 bg-white hover:border-ink-400 min-w-0"
								@click="openPhotos(photos.photos, i)"
							>
								<img
									:src="p.file_url"
									:alt="p.caption"
									loading="lazy"
									class="w-full aspect-[4/3] object-cover bg-ink-100"
								/>
								<span class="block px-2.5 py-2">
									<span
										class="block text-xs font-medium text-ink-900 line-clamp-2"
										>{{ p.caption }}</span
									>
									<span class="block text-[11px] text-ink-500 mt-0.5"
										>{{ fmtDate(p.taken_on) }} ·
										{{ __("{0}% done", [Math.round(p.progress)]) }}</span
									>
								</span>
							</button>
						</div>
						<button
							v-if="photos.total > photos.photos.length"
							type="button"
							class="mt-4 w-full sm:w-auto text-sm px-4 py-3 sm:py-2 border border-ink-200 rounded-md bg-white text-ink-800 hover:bg-ink-50"
							@click="loadPhotos(true)"
						>
							{{
								__("Show older photos ({0} more)", [
									photos.total - photos.photos.length,
								])
							}}
						</button>
					</template>
				</section>
			</div>
		</template>

		<AttachmentLightbox
			v-if="lightbox"
			:items="lightbox.items"
			:index="lightbox.index"
			@update:index="(i) => (lightbox.index = i)"
			@close="lightbox = null"
		/>
	</div>
</template>

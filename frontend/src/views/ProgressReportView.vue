<script setup>
// Project Progress Report — Daily / Weekly / Monthly (S167 / S258–S266). A Vue report
// surface rendered inside DeskShell. All rollups are computed server-side against a
// moving date window (buildsuite_core.api.progress_report); this view renders them.
//
// Audience (S258/S266): `client` (default) is a document you can hand to the customer —
// commercial figures (supplier spend, PO/MR values) are dropped, and it leads with the
// programme position + a look-ahead + site photographs. `internal` shows everything and
// carries a "not for issue" banner. PDF export = window.print() + the global .report-root
// print rules; the user picks "Save as PDF".
import { computed, ref, watch } from "vue";
import { useRoute, useRouter, RouterLink } from "vue-router";
import StatusBadge from "@/components/StatusBadge.vue";
import { fmtINR, fmtCompactINR, fmtDate, dateLocale, LATN_DATE } from "@/utils/format";
import { getProgressReport } from "@/data/progressReportApi";
import { __ } from "@/utils/translate";

const route = useRoute();
const router = useRouter();

const VALID_PERIODS = ["daily", "weekly", "monthly"];
const VALID_AUDIENCES = ["client", "internal"];
const projectId = computed(() => route.params.id);
const period = ref(VALID_PERIODS.includes(route.query.period) ? route.query.period : "weekly");
const audience = ref(
	VALID_AUDIENCES.includes(route.query.audience) ? route.query.audience : "client"
);
const reportDate = ref(/^\d{4}-\d{2}-\d{2}$/.test(route.query.date) ? route.query.date : "");

const report = ref(null);
const loading = ref(true);
const error = ref("");

async function load() {
	loading.value = true;
	error.value = "";
	try {
		report.value = await getProgressReport(
			projectId.value,
			period.value,
			reportDate.value || undefined,
			audience.value
		);
		if (!reportDate.value && report.value?.date) reportDate.value = report.value.date;
	} catch (err) {
		error.value = err.message || __("Failed to load the progress report.");
		report.value = null;
	} finally {
		loading.value = false;
	}
}
load();

watch([period, reportDate, audience], () => {
	router.replace({
		query: {
			period: period.value,
			audience: audience.value,
			...(reportDate.value ? { date: reportDate.value } : {}),
		},
	});
	load();
});

const isClient = computed(() => audience.value === "client");
const project = computed(() => report.value?.project);
const company = computed(() => report.value?.company || {});
const window_ = computed(() => report.value?.window || {});
const lookAhead = computed(() => report.value?.look_ahead || {});
const programme = computed(() => report.value?.programme || {});
const stats = computed(() => report.value?.task_stats || {});
const kpis = computed(() => report.value?.kpis || {});
const labour = computed(() => kpis.value.labour || {});
const materials = computed(() => report.value?.materials || {});
const variations = computed(() => report.value?.variations || { items: [], value: 0 });
const currentStages = computed(() => (report.value?.stages || []).filter((s) => s.is_current));
const otherStages = computed(() => (report.value?.stages || []).filter((s) => !s.is_current));

const periodLabel = computed(
	() =>
		({ daily: __("Daily report"), weekly: __("Weekly report"), monthly: __("Monthly report") }[
			period.value
		])
);

// Company monogram — up to two words, so "Acme Commercial Pvt Ltd" reads AC.
const companyMonogram = computed(() => {
	const name = company.value.name || "BuildSuite";
	return name
		.split(/\s+/)
		.filter((w) => !/^(pvt|private|ltd|limited|llp|inc|co|and|&)$/i.test(w))
		.slice(0, 2)
		.map((w) => w[0]?.toUpperCase() || "")
		.join("");
});

function plural(n, one, many) {
	return n === 1 ? one : many;
}
const summarySentences = computed(() => {
	if (!report.value) return [];
	const t = stats.value;
	const k = kpis.value;
	const pr = programme.value;
	const out = [];
	if (isClient.value) {
		out.push(
			`The works are ${pr.actual}% complete against a programme position of ${Math.round(
				pr.expected
			)}% as at ${fmtDate(window_.value.end)}.`
		);
		out.push(
			pr.slip_days > 0
				? `This represents a slippage of approximately ${pr.slip_days} ${plural(
						pr.slip_days,
						"day",
						"days"
				  )} against programme.`
				: "The works are on or ahead of programme."
		);
		if (currentStages.value.length) {
			const named = currentStages.value
				.map((s) => `${s.name}${s.pct !== null ? ` (${s.pct}% complete)` : ""}`)
				.join(", ");
			out.push(
				`Work is currently in ${
					currentStages.value.length === 1 ? "the" : "the following stages:"
				} ${named}${currentStages.value.length === 1 ? " stage" : ""}.`
			);
		}
		const advanced = (report.value.task_activity || []).filter((r) => r.delta > 0);
		if (advanced.length)
			out.push(
				`${advanced.length} ${plural(
					advanced.length,
					"activity",
					"activities"
				)} advanced during the period${
					k.tasks_completed ? `, of which ${k.tasks_completed} reached completion` : ""
				}.`
			);
		if (labour.value.total)
			out.push(
				`${labour.value.total} ${plural(
					labour.value.total,
					"labour-day",
					"labour-days"
				)} were deployed on site.`
			);
		if (k.blockers)
			out.push(
				`${k.blockers} ${plural(
					k.blockers,
					"constraint",
					"constraints"
				)} affecting progress ${plural(
					k.blockers,
					"is",
					"are"
				)} listed under Delays & constraints.`
			);
		if (variations.value.items.length)
			out.push(
				`${variations.value.items.length} ${plural(
					variations.value.items.length,
					"variation",
					"variations"
				)} chargeable to the contract ${plural(
					variations.value.items.length,
					"was",
					"were"
				)} raised in the period.`
			);
		return out;
	}
	out.push(
		`Project is ${pr.actual}% complete against ${Math.round(
			pr.expected
		)}% expected by ${fmtDate(window_.value.end)}${
			pr.slip_days > 0
				? ` — ${pr.slip_days} ${plural(pr.slip_days, "day", "days")} behind programme`
				: " — on or ahead of programme"
		}.`
	);
	out.push(
		`Of ${t.total} tasks, ${t.completed} complete, ${t.in_progress} in progress, ${
			t.yet_to_start
		} not started${t.delayed ? `, ${t.delayed} in delay` : ""}${
			t.blocked ? `, ${t.blocked} blocked` : ""
		}.`
	);
	if (k.tasks_completed)
		out.push(
			`${k.tasks_completed} ${plural(
				k.tasks_completed,
				"task",
				"tasks"
			)} completed in this period.`
		);
	if (k.entries)
		out.push(
			`${k.entries} progress ${plural(k.entries, "entry", "entries")} filed; ${
				labour.value.total
			} ${plural(labour.value.total, "labour-day", "labour-days")} deployed (${
				labour.value.skilled
			} skilled / ${labour.value.unskilled} unskilled).`
		);
	if (k.deliveries)
		out.push(`${k.deliveries} ${plural(k.deliveries, "delivery", "deliveries")} received.`);
	if (k.blockers)
		out.push(
			`${k.blockers} ${plural(
				k.blockers,
				"blocker",
				"blockers"
			)} raised — see Delays & constraints.`
		);
	if (k.scope_changes)
		out.push(
			`${k.scope_changes} scope ${plural(k.scope_changes, "change", "changes")} raised.`
		);
	if (t.overdue)
		out.push(`${t.overdue} ${plural(t.overdue, "task is", "tasks are")} currently overdue.`);
	return out;
});

const STAGE_TONE = {
	Complete: "bg-success-50 text-success-700",
	Overdue: "bg-danger-50 text-danger-700",
	"Not started": "bg-ink-100 text-ink-600",
	"In progress": "bg-info-50 text-info-700",
};
const STAGE_BAR = {
	Complete: "bg-success-500",
	Overdue: "bg-danger-500",
	"Not started": "bg-ink-300",
	"In progress": "bg-brand-500",
};
function grnTone(s) {
	if (["Completed", "To Bill"].includes(s)) return "bg-success-50 text-success-700";
	if (s === "Draft") return "bg-ink-100 text-ink-700";
	return "bg-warning-50 text-warning-700";
}

const showAllPhotos = ref(false);
const PHOTO_CAP = { daily: 8, weekly: 12, monthly: 18 };
const photos = computed(() => report.value?.photos || []);
const photoCap = computed(() => PHOTO_CAP[period.value] ?? 12);
const shownPhotos = computed(() =>
	showAllPhotos.value ? photos.value : photos.value.slice(0, photoCap.value)
);
const photosCurated = computed(() => !showAllPhotos.value && photos.value.length > photoCap.value);
// Distinct activities (by task caption) the photos span — for the curation caption.
const photoActivityCount = computed(() => new Set(photos.value.map((p) => p.caption)).size);
// The grid densifies as the set grows: a few photos get room; many go compact. Print
// columns/height ride out as CSS custom properties so one @media print rule honours them.
//   ≤4 → 2-up large · ≤9 → 3-up medium · 10+ → 4-up compact
const photoLayout = computed(() => {
	const n = shownPhotos.value.length;
	if (n <= 4)
		return { grid: "grid-cols-1 sm:grid-cols-2", img: "h-52", cols: 2, printH: "58mm" };
	if (n <= 9)
		return { grid: "grid-cols-2 sm:grid-cols-3", img: "h-36", cols: 3, printH: "40mm" };
	return {
		grid: "grid-cols-2 sm:grid-cols-3 lg:grid-cols-4",
		img: "h-28",
		cols: 4,
		printH: "30mm",
	};
});

function generatedOnLabel() {
	return new Date().toLocaleString(dateLocale(), {
		...LATN_DATE,
		dateStyle: "medium",
		timeStyle: "short",
	});
}
function printReport() {
	window.print();
}
function backToProject() {
	router.push(`/projects/${projectId.value}`);
}
</script>

<template>
	<div class="bg-white min-h-full report-root">
		<!-- Control bar (hidden in print) -->
		<header class="border-b border-ink-200 bg-white sticky top-0 z-10 print:hidden">
			<div class="max-w-5xl mx-auto px-6 py-3 flex items-center gap-3 flex-wrap">
				<button
					type="button"
					class="text-xs text-ink-600 hover:text-ink-900 flex items-center gap-1"
					@click="backToProject"
				>
					<span class="bidi-arrow">←</span><span>{{ __("Back to project") }}</span>
				</button>
				<span class="text-ink-300">|</span>
				<div class="flex border border-ink-200 rounded overflow-hidden">
					<button
						v-for="p in VALID_PERIODS"
						:key="p"
						type="button"
						class="px-3 py-1 text-xs capitalize border-s border-ink-200 first:border-s-0"
						:class="
							period === p
								? 'bg-brand-50 text-brand-700 font-medium'
								: 'bg-white text-ink-600 hover:bg-ink-50'
						"
						@click="period = p"
					>
						{{ __(p) }}
					</button>
				</div>
				<span class="text-ink-300">|</span>
				<!-- Audience: client (redacted, default) vs internal (full). -->
				<div class="flex border border-ink-200 rounded overflow-hidden">
					<button
						v-for="a in VALID_AUDIENCES"
						:key="a"
						type="button"
						class="px-3 py-1 text-xs capitalize border-s border-ink-200 first:border-s-0"
						:class="
							audience === a
								? 'bg-brand-50 text-brand-700 font-medium'
								: 'bg-white text-ink-600 hover:bg-ink-50'
						"
						@click="audience = a"
					>
						{{ __(a) }}
					</button>
				</div>
				<label class="text-xs text-ink-500">{{ __("As of") }}</label>
				<input
					v-model="reportDate"
					type="date"
					class="text-xs px-2 py-1 border border-ink-200 rounded bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
				/>
				<button
					type="button"
					class="ms-auto text-xs px-3 py-1.5 rounded bg-ink-900 text-white hover:bg-ink-800 flex items-center gap-1.5"
					:title="__('Opens the browser print dialog. Pick \'Save as PDF\' to export.')"
					@click="printReport"
				>
					<svg
						width="14"
						height="14"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.75"
						stroke-linecap="round"
						stroke-linejoin="round"
					>
						<polyline points="6 9 6 2 18 2 18 9" />
						<path
							d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"
						/>
						<rect x="6" y="14" width="12" height="8" />
					</svg>
					<span>{{ __("Export PDF") }}</span>
				</button>
			</div>
		</header>

		<div v-if="loading" class="max-w-5xl mx-auto px-6 py-16 text-center text-sm text-ink-400">
			{{ __("Building report…") }}
		</div>
		<div v-else-if="error" class="max-w-5xl mx-auto px-6 py-16 text-center">
			<div class="text-sm text-danger-700">{{ error }}</div>
			<RouterLink
				to="/projects"
				class="text-brand-700 hover:underline text-sm mt-2 inline-block"
			>
				<span class="bidi-arrow">←</span> {{ __("Back to projects") }}
			</RouterLink>
		</div>

		<main v-else-if="project" class="report-content max-w-5xl mx-auto px-6 py-8">
			<!-- Internal watermark: the paper must say it isn't the client's copy. -->
			<div
				v-if="!isClient"
				class="report-section mb-5 flex items-center gap-2 px-3 py-2 rounded-lg bg-warning-50 border border-warning-200"
			>
				<span class="text-[11px] text-warning-700">
					<strong>{{ __("Internal report.") }}</strong>
					{{
						__(
							"Contains supplier pricing and procurement commitments — not for issue to the client. Switch to the client audience before sharing."
						)
					}}
				</span>
			</div>

			<!-- Letterhead (client) -->
			<section
				v-if="isClient"
				class="report-section mb-6 pb-4 border-b-2 border-ink-900 flex items-center gap-3"
			>
				<img
					v-if="company.logo"
					:src="company.logo"
					:alt="company.name"
					class="h-11 w-auto object-contain flex-shrink-0"
				/>
				<div
					v-else
					class="h-11 w-11 rounded-lg bg-brand-600 text-white flex items-center justify-center font-semibold text-base flex-shrink-0"
				>
					{{ companyMonogram }}
				</div>
				<div>
					<div class="text-lg font-semibold text-ink-900 leading-tight">
						{{ company.name }}
					</div>
					<div
						v-if="company.subtext"
						class="text-[11px] text-ink-500 mt-0.5 whitespace-pre-line"
					>
						{{ company.subtext }}
					</div>
				</div>
			</section>

			<!-- Cover header — title band -->
			<section class="report-section mb-6 rounded-xl overflow-hidden border border-ink-200">
				<div class="px-5 py-4 bg-ink-900 text-white">
					<div class="text-[10px] uppercase tracking-[0.18em] text-white/70">
						{{ periodLabel }}
					</div>
					<h1 class="text-2xl font-semibold mt-1 leading-tight">{{ project.name }}</h1>
					<div class="text-sm text-white/80 mt-1">
						{{ project.client || "—" }} · {{ project.code }}
					</div>
				</div>
				<div class="grid grid-cols-2 md:grid-cols-4 divide-x divide-ink-100 bg-white">
					<div class="px-4 py-3">
						<div class="text-ink-500 uppercase tracking-wider text-[10px]">
							{{ __("Reporting period") }}
						</div>
						<div class="text-ink-900 font-medium mt-0.5 text-xs">
							{{ fmtDate(window_.start) }} <span class="bidi-arrow">→</span>
							{{ fmtDate(window_.end) }}
						</div>
					</div>
					<div class="px-4 py-3">
						<div class="text-ink-500 uppercase tracking-wider text-[10px]">
							{{ __("Contract programme") }}
						</div>
						<div class="text-ink-900 font-medium mt-0.5 text-xs">
							{{ fmtDate(project.start_date) }} <span class="bidi-arrow">→</span>
							{{ fmtDate(project.end_date) }}
						</div>
					</div>
					<div class="px-4 py-3">
						<div class="text-ink-500 uppercase tracking-wider text-[10px]">
							{{ __("Project Manager") }}
						</div>
						<div class="text-ink-900 font-medium mt-0.5 text-xs">
							{{ project.pm_name || "—" }}
						</div>
					</div>
					<div class="px-4 py-3">
						<div class="text-ink-500 uppercase tracking-wider text-[10px]">
							{{ __("Progress") }}
						</div>
						<div class="flex items-baseline gap-1.5 mt-0.5">
							<span class="text-ink-900 font-semibold tabular-nums"
								>{{ programme.actual }}%</span
							>
							<StatusBadge :status="project.status" />
						</div>
					</div>
				</div>
			</section>

			<!-- Executive summary -->
			<section class="report-section mb-6">
				<h2 class="rpt-h2">{{ __("Executive summary") }}</h2>
				<div
					class="card p-4 bg-brand-50/40 border border-brand-100 rounded-lg text-sm text-ink-800 leading-relaxed"
				>
					<p v-for="(s, i) in summarySentences" :key="i" class="mb-1 last:mb-0">
						{{ s }}
					</p>
					<p v-if="!summarySentences.length" class="text-ink-500 italic">
						{{ __("No project data available.") }}
					</p>
				</div>
			</section>

			<!-- Programme position -->
			<section class="report-section mb-6">
				<h2 class="rpt-h2">
					{{
						isClient
							? __("Progress against programme")
							: __("Project progress & schedule position")
					}}
				</h2>
				<div class="card p-4 border border-ink-200 rounded-lg">
					<div class="grid grid-cols-2 md:grid-cols-4 gap-4 mb-4">
						<div>
							<div class="text-[10px] uppercase tracking-wider text-ink-500">
								{{ __("Actual") }}
							</div>
							<div class="text-xl font-semibold text-ink-900 tabular-nums mt-1">
								{{ programme.actual }}%
							</div>
						</div>
						<div>
							<div class="text-[10px] uppercase tracking-wider text-ink-500">
								{{ __("Programme") }}
							</div>
							<div class="text-xl font-semibold text-ink-500 tabular-nums mt-1">
								{{ Math.round(programme.expected) }}%
							</div>
						</div>
						<div>
							<div class="text-[10px] uppercase tracking-wider text-ink-500">
								{{ __("Variance") }}
							</div>
							<div
								class="text-xl font-semibold tabular-nums mt-1"
								:class="
									programme.variance < 0 ? 'text-danger-700' : 'text-success-700'
								"
							>
								{{ programme.variance > 0 ? "+" : "" }}{{ programme.variance }}%
							</div>
						</div>
						<div>
							<div class="text-[10px] uppercase tracking-wider text-ink-500">
								{{ __("Position") }}
							</div>
							<div
								class="text-xl font-semibold tabular-nums mt-1"
								:class="
									programme.slip_days > 0
										? 'text-danger-700'
										: 'text-success-700'
								"
							>
								{{
									programme.slip_days > 0
										? __("{0}d behind", [programme.slip_days])
										: __("On programme")
								}}
							</div>
						</div>
					</div>
					<!-- Actual bar with the programme position marked by a tick. -->
					<div class="relative h-3 bg-ink-100 rounded-full overflow-hidden">
						<div
							class="h-full rounded-full"
							:class="programme.slip_days > 0 ? 'bg-warning-500' : 'bg-success-500'"
							:style="`width:${programme.actual}%`"
						></div>
						<span
							class="absolute top-0 bottom-0 w-0.5 stage-progress-tick"
							:style="`inset-inline-start:${Math.min(99.5, programme.expected)}%`"
						></span>
					</div>
					<div class="flex items-center justify-between text-[11px] text-ink-500 mt-1.5">
						<span
							>{{ isClient ? __("Contract start") : __("Start") }}
							{{ fmtDate(project.start_date) }}</span
						>
						<span
							v-if="programme.days_left != null && programme.days_left < 0"
							class="text-danger-700 font-medium"
						>
							{{ -programme.days_left }} {{ __("days past") }}
							{{ isClient ? __("contract completion") : __("end date") }} ·
							{{ fmtDate(project.end_date) }}
						</span>
						<span v-else-if="programme.days_left != null">
							{{ programme.days_left }} {{ __("days to") }}
							{{ isClient ? __("contract completion") : __("end date") }} ·
							{{ fmtDate(project.end_date) }}
						</span>
						<span v-else>
							{{ isClient ? __("Contract completion") : __("End date") }}
							{{ fmtDate(project.end_date) }}
						</span>
					</div>
				</div>
			</section>

			<!-- Key metrics -->
			<section class="report-section mb-6">
				<h2 class="rpt-h2">{{ __("Key metrics") }}</h2>
				<div class="grid grid-cols-2 md:grid-cols-4 gap-3">
					<div
						class="card p-3 border border-ink-200 border-s-2 border-s-success-500 rounded-lg"
					>
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ __("Tasks completed") }}
						</div>
						<div class="text-xl font-semibold text-ink-900 tabular-nums mt-1">
							{{ kpis.tasks_completed }}
						</div>
						<div class="text-[10px] text-ink-400 mt-0.5">
							{{ __("in this period") }}
						</div>
					</div>
					<div v-if="!isClient" class="p-3 border border-ink-200 rounded-lg">
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ __("Progress entries") }}
						</div>
						<div class="text-xl font-semibold text-ink-900 tabular-nums mt-1">
							{{ kpis.entries }}
						</div>
						<div class="text-[10px] text-ink-400 mt-0.5">
							{{ __("site updates filed") }}
						</div>
					</div>
					<div
						class="card p-3 border border-ink-200 border-s-2 border-s-brand-500 rounded-lg"
					>
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ __("Labour-days") }}
						</div>
						<div class="text-xl font-semibold text-ink-900 tabular-nums mt-1">
							{{ labour.total }}
						</div>
						<div class="text-[10px] text-ink-400 mt-0.5">
							{{ labour.skilled }} {{ __("skilled") }} · {{ labour.unskilled }}
							{{ __("unskilled") }}
						</div>
					</div>
					<div
						class="card p-3 border border-ink-200 border-s-2 border-s-info-500 rounded-lg"
					>
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ __("Deliveries received") }}
						</div>
						<div class="text-xl font-semibold text-ink-900 tabular-nums mt-1">
							{{ kpis.deliveries }}
						</div>
						<div class="text-[10px] text-ink-400 mt-0.5">
							{{ __("goods receipts") }}
						</div>
					</div>
					<!-- Commercial: internal only. -->
					<div v-if="!isClient" class="p-3 border border-ink-200 rounded-lg">
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ __("Materials ordered") }}
						</div>
						<div class="text-xl font-semibold text-ink-900 tabular-nums mt-1">
							{{ fmtCompactINR(kpis.po_value) }}
						</div>
						<div class="text-[10px] text-ink-400 mt-0.5">
							{{
								kpis.po_count === 1
									? __("{0} PO placed", [kpis.po_count])
									: __("{0} POs placed", [kpis.po_count])
							}}
						</div>
					</div>
					<div
						class="card p-3 border border-ink-200 border-s-2 border-s-warning-500 rounded-lg"
					>
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ isClient ? __("Variations raised") : __("Scope changes") }}
						</div>
						<div class="text-xl font-semibold text-ink-900 tabular-nums mt-1">
							{{ isClient ? variations.items.length : kpis.scope_changes }}
						</div>
						<div class="text-[10px] text-ink-400 mt-0.5">
							{{ kpis.scos_approved }} {{ __("approved") }} ·
							{{ kpis.scos_pending }} {{ __("pending") }}
						</div>
					</div>
					<div
						class="card p-3 border border-ink-200 rounded-lg border-s-2"
						:class="kpis.blockers ? 'border-s-danger-500' : 'border-s-ink-200'"
					>
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ __("Blockers raised") }}
						</div>
						<div
							class="text-xl font-semibold tabular-nums mt-1"
							:class="kpis.blockers ? 'text-danger-700' : 'text-ink-900'"
						>
							{{ kpis.blockers }}
						</div>
						<div class="text-[10px] text-ink-400 mt-0.5">
							{{ __("via progress entries") }}
						</div>
					</div>
					<div class="p-3 border border-ink-200 rounded-lg">
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ __("Attachments added") }}
						</div>
						<div class="text-xl font-semibold text-ink-900 tabular-nums mt-1">
							{{ kpis.attachments }}
						</div>
						<div class="text-[10px] text-ink-400 mt-0.5">
							{{ __("files uploaded") }}
						</div>
					</div>
				</div>
			</section>

			<!-- Task activity -->
			<section class="report-section mb-6">
				<h2 class="rpt-h2">
					{{ isClient ? __("Work progressed this period") : __("Task activity") }}
				</h2>
				<div
					v-if="report.task_activity.length"
					class="border border-ink-200 rounded-lg overflow-hidden"
				>
					<table class="w-full text-xs">
						<thead class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px]">
							<tr>
								<th class="text-start px-3 py-2">{{ __("Task") }}</th>
								<th class="text-start px-3 py-2">{{ __("Status") }}</th>
								<th class="text-end px-3 py-2">{{ __("Moved") }}</th>
								<th class="text-end px-3 py-2">{{ __("Progress") }}</th>
								<th class="text-start px-3 py-2">{{ __("Last update") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="t in report.task_activity"
								:key="t.id"
								class="border-t border-ink-100"
							>
								<td class="px-3 py-2 text-ink-900">{{ t.name }}</td>
								<td class="px-3 py-2"><StatusBadge :status="t.status" /></td>
								<td
									class="px-3 py-2 text-end tabular-nums"
									:class="t.delta > 0 ? 'text-success-700' : 'text-ink-400'"
								>
									{{ t.delta > 0 ? "+" : "" }}{{ t.delta }}%
								</td>
								<td class="px-3 py-2 text-end tabular-nums text-ink-700">
									{{ t.progress }}%
								</td>
								<td class="px-3 py-2 text-ink-500">
									{{ fmtDate(t.last_update) }}
								</td>
							</tr>
						</tbody>
					</table>
				</div>
				<div v-else class="text-xs text-ink-500 italic">
					{{ __("No task activity recorded in this period.") }}
				</div>
			</section>

			<!-- Stage progress -->
			<section class="report-section mb-6">
				<h2 class="rpt-h2">{{ __("Stage progress") }}</h2>

				<!-- Current stage(s) get the space; the rest is context underneath. -->
				<div v-if="currentStages.length" class="mb-3">
					<div
						class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1.5"
					>
						{{ __("Current stage") }}{{ currentStages.length === 1 ? "" : "s" }}
					</div>
					<div class="grid grid-cols-1 gap-3">
						<div
							v-for="s in currentStages"
							:key="s.id"
							class="card p-4 border border-brand-200 bg-brand-50/30 rounded-lg"
						>
							<div class="flex items-start justify-between gap-3 mb-2">
								<div class="min-w-0">
									<div class="text-base font-semibold text-ink-900">
										{{ s.name }}
									</div>
									<div class="text-[11px] text-ink-600 mt-0.5">
										{{ fmtDate(s.planned_start) }}
										<span class="bidi-arrow">→</span>
										{{ fmtDate(s.planned_end) }}
										<template
											v-if="
												s.days_left !== null && s.days_left !== undefined
											"
										>
											·
											<span
												:class="
													s.days_left < 0
														? 'text-danger-700 font-medium'
														: 'text-ink-600'
												"
											>
												{{
													s.days_left >= 0
														? `${s.days_left} day${
																s.days_left === 1 ? "" : "s"
														  } remaining`
														: `${-s.days_left} days overdue`
												}}
											</span>
										</template>
									</div>
								</div>
								<div class="text-end flex-shrink-0">
									<div
										class="text-2xl font-semibold text-ink-900 tabular-nums leading-none"
									>
										<template v-if="s.pct !== null">{{ s.pct }}%</template>
										<span v-else class="text-ink-400 text-base">—</span>
									</div>
									<div
										class="text-[10px] uppercase tracking-wider text-ink-500 mt-1"
									>
										{{ __("complete") }}
									</div>
								</div>
							</div>
							<div
								class="h-2.5 bg-white border border-ink-200 rounded-full overflow-hidden"
							>
								<div
									class="h-full rounded-full"
									:class="STAGE_BAR[s.state]"
									:style="`width:${s.pct || 0}%`"
								></div>
							</div>
							<div
								class="flex items-center justify-between text-[11px] text-ink-600 mt-1.5"
							>
								<span>{{
									s.task_count === 1
										? __("{0} of {1} activity complete", [
												s.done_count,
												s.task_count,
										  ])
										: __("{0} of {1} activities complete", [
												s.done_count,
												s.task_count,
										  ])
								}}</span>
								<span
									:class="[
										'px-2 py-0.5 rounded-full font-medium',
										STAGE_TONE[s.state],
									]"
									>{{ __(s.state) }}</span
								>
							</div>
							<div v-if="s.description" class="text-xs text-ink-700 mt-2">
								{{ s.description }}
							</div>
						</div>
					</div>
				</div>

				<!-- Remaining stages that touch the period -->
				<div v-if="otherStages.length">
					<div
						v-if="currentStages.length"
						class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1.5"
					>
						{{ __("Other stages in this period") }}
					</div>
					<div class="card border border-ink-200 rounded-lg overflow-hidden">
						<table class="w-full text-xs">
							<thead
								class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px]"
							>
								<tr>
									<th class="text-start px-3 py-2">{{ __("Stage") }}</th>
									<th class="text-start px-3 py-2">{{ __("Planned") }}</th>
									<th class="text-start px-3 py-2 w-32">
										{{ __("Completion") }}
									</th>
									<th class="text-start px-3 py-2">{{ __("Status") }}</th>
								</tr>
							</thead>
							<tbody>
								<tr
									v-for="s in otherStages"
									:key="s.id"
									class="border-t border-ink-100"
								>
									<td class="px-3 py-2 text-ink-900">
										{{ s.name }}
										<span
											v-if="
												!isClient &&
												s.workflow_state &&
												s.workflow_state !== 'Approved'
											"
											class="ms-1.5 text-[10px] px-1.5 py-0.5 rounded-full bg-warning-50 text-warning-700"
											>{{ __("plan") }}
											{{ s.workflow_state.toLowerCase() }}</span
										>
									</td>
									<td class="px-3 py-2 text-ink-500 whitespace-nowrap">
										{{ fmtDate(s.planned_start) }}
										<span class="bidi-arrow">→</span>
										{{ fmtDate(s.planned_end) }}
									</td>
									<td class="px-3 py-2">
										<div class="flex items-center gap-2">
											<div
												class="flex-1 h-1.5 bg-ink-100 rounded-full overflow-hidden"
											>
												<div
													class="h-full rounded-full"
													:class="STAGE_BAR[s.state]"
													:style="`width:${s.pct || 0}%`"
												></div>
											</div>
											<span class="tabular-nums text-ink-700 w-9 text-end">
												<template v-if="s.pct !== null"
													>{{ s.pct }}%</template
												>
												<template v-else>—</template>
											</span>
										</div>
									</td>
									<td class="px-3 py-2">
										<span
											:class="[
												'text-[10px] px-2 py-0.5 rounded-full font-medium whitespace-nowrap',
												STAGE_TONE[s.state],
											]"
											>{{ __(s.state) }}</span
										>
									</td>
								</tr>
							</tbody>
						</table>
					</div>
				</div>

				<div
					v-if="![...currentStages, ...otherStages].length"
					class="text-xs text-ink-500 italic"
				>
					{{ __("No stages touch this period.") }}
				</div>
			</section>

			<!-- Materials (deliveries always; commercial figures internal only) -->
			<section class="report-section mb-6 page-break-inside-avoid">
				<h2 class="rpt-h2">
					{{ isClient ? __("Materials received on site") : __("Materials") }}
				</h2>
				<div v-if="!isClient" class="grid grid-cols-1 md:grid-cols-3 gap-3 mb-3">
					<div class="p-3 border border-ink-200 rounded-lg">
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ __("Material requests raised") }}
						</div>
						<div class="text-xl font-semibold text-ink-900 tabular-nums mt-1">
							{{ materials.mr_count }}
						</div>
					</div>
					<div class="p-3 border border-ink-200 rounded-lg">
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ __("Purchase orders placed") }}
						</div>
						<div class="text-xl font-semibold text-ink-900 tabular-nums mt-1">
							{{ materials.po_count }}
						</div>
						<div class="text-[10px] text-ink-400 mt-0.5">
							{{ fmtCompactINR(materials.po_value) }} {{ __("committed") }}
						</div>
					</div>
					<div class="p-3 border border-ink-200 rounded-lg">
						<div class="text-[10px] uppercase tracking-wider text-ink-500">
							{{ __("Goods received on site") }}
						</div>
						<div class="text-xl font-semibold text-ink-900 tabular-nums mt-1">
							{{ materials.grn_count }}
						</div>
					</div>
				</div>
				<div
					v-if="materials.grns.length"
					class="border border-ink-200 rounded-lg overflow-hidden"
				>
					<table class="w-full text-xs">
						<thead class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px]">
							<tr>
								<th class="text-start px-3 py-2">{{ __("Date") }}</th>
								<th class="text-start px-3 py-2">{{ __("Item") }}</th>
								<th v-if="!isClient" class="text-start px-3 py-2">
									{{ __("Supplier") }}
								</th>
								<th class="text-end px-3 py-2">{{ __("Qty") }}</th>
								<th class="text-start px-3 py-2">{{ __("Status") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="(g, i) in materials.grns"
								:key="i"
								class="border-t border-ink-100"
							>
								<td class="px-3 py-2 text-ink-500 whitespace-nowrap">
									{{ fmtDate(g.date) }}
								</td>
								<td class="px-3 py-2 text-ink-900">{{ g.item }}</td>
								<td v-if="!isClient" class="px-3 py-2 text-ink-700">
									{{ g.supplier }}
								</td>
								<td class="px-3 py-2 text-end tabular-nums">
									{{ g.qty }} {{ g.uom }}
								</td>
								<td class="px-3 py-2">
									<span
										class="text-[10px] px-2 py-0.5 rounded-full font-medium"
										:class="grnTone(g.status)"
									>
										{{ __(g.status) }}
									</span>
								</td>
							</tr>
						</tbody>
					</table>
				</div>
				<div v-else class="text-xs text-ink-500 italic">
					{{ __("No deliveries received in this period.") }}
				</div>
			</section>

			<!-- Variations (client) / Scope changes (internal) -->
			<section v-if="isClient && variations.items.length" class="report-section mb-6">
				<h2 class="rpt-h2">{{ __("Variations") }}</h2>
				<div class="border border-ink-200 rounded-lg overflow-hidden">
					<table class="w-full text-xs">
						<thead class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px]">
							<tr>
								<th class="text-start px-3 py-2">{{ __("Raised") }}</th>
								<th class="text-start px-3 py-2">{{ __("Variation") }}</th>
								<th class="text-start px-3 py-2">{{ __("Status") }}</th>
								<th class="text-end px-3 py-2">{{ __("Chargeable") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="s in variations.items"
								:key="s.id"
								class="border-t border-ink-100"
							>
								<td class="px-3 py-2 text-ink-500 whitespace-nowrap">
									{{ fmtDate(s.raised_date) }}
								</td>
								<td class="px-3 py-2 text-ink-900">{{ s.title }}</td>
								<td class="px-3 py-2"><StatusBadge :status="s.status" /></td>
								<td class="px-3 py-2 text-end tabular-nums">
									{{ fmtINR(s.impact) }}
								</td>
							</tr>
							<tr class="border-t border-ink-200 bg-ink-50/60 font-medium">
								<td class="px-3 py-2 text-ink-700" colspan="3">
									{{ __("Approved chargeable this period") }}
								</td>
								<td class="px-3 py-2 text-end tabular-nums text-ink-900">
									{{ fmtINR(variations.value) }}
								</td>
							</tr>
						</tbody>
					</table>
				</div>
			</section>
			<section
				v-else-if="!isClient && report.scope_changes.length"
				class="report-section mb-6"
			>
				<h2 class="rpt-h2">{{ __("Scope changes") }}</h2>
				<div class="border border-ink-200 rounded-lg overflow-hidden">
					<table class="w-full text-xs">
						<thead class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px]">
							<tr>
								<th class="text-start px-3 py-2">{{ __("Raised") }}</th>
								<th class="text-start px-3 py-2">{{ __("Title") }}</th>
								<th class="text-start px-3 py-2">{{ __("Status") }}</th>
								<th class="text-end px-3 py-2">{{ __("Cost impact") }}</th>
								<th class="text-start px-3 py-2">{{ __("Recoverable") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="s in report.scope_changes"
								:key="s.id"
								class="border-t border-ink-100"
							>
								<td class="px-3 py-2 text-ink-500 whitespace-nowrap">
									{{ fmtDate(s.raised_date) }}
								</td>
								<td class="px-3 py-2 text-ink-900">{{ s.title }}</td>
								<td class="px-3 py-2"><StatusBadge :status="s.status" /></td>
								<td class="px-3 py-2 text-end tabular-nums">
									{{ fmtINR(s.impact) }}
								</td>
								<td class="px-3 py-2 text-ink-700">
									{{ s.recoverable ? __("Yes") : __("No") }}
								</td>
							</tr>
						</tbody>
					</table>
				</div>
			</section>

			<!-- Delays & constraints -->
			<section v-if="report.blockers.length" class="report-section mb-6">
				<h2 class="rpt-h2">
					{{ isClient ? __("Delays & constraints") : __("Issues raised") }}
				</h2>
				<ul class="space-y-2">
					<li
						v-for="b in report.blockers"
						:key="b.id"
						class="p-3 border border-danger-200 bg-danger-50/30 rounded-lg flex gap-3"
					>
						<span class="text-danger-700 text-base flex-shrink-0">🚩</span>
						<div class="flex-1 min-w-0">
							<div class="text-sm font-medium text-ink-900">{{ b.task }}</div>
							<div class="text-xs text-ink-700 mt-1 whitespace-pre-line">
								{{ b.note }}
							</div>
							<div class="text-[11px] text-ink-500 mt-1">
								{{ fmtDate(b.entry_date) }} · {{ b.owner }}
							</div>
						</div>
					</li>
				</ul>
			</section>

			<!-- Look-ahead -->
			<section class="report-section mb-6">
				<h2 class="rpt-h2">
					{{ __("Coming up") }} · {{ fmtDate(lookAhead.start) }}
					<span class="bidi-arrow">→</span>
					{{ fmtDate(lookAhead.end) }}
				</h2>
				<div
					v-if="report.look_ahead_tasks.length"
					class="border border-ink-200 rounded-lg overflow-hidden"
				>
					<table class="w-full text-xs">
						<thead class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px]">
							<tr>
								<th class="text-start px-3 py-2">{{ __("Due") }}</th>
								<th class="text-start px-3 py-2">{{ __("Task") }}</th>
								<th class="text-start px-3 py-2">{{ __("Status") }}</th>
								<th class="text-end px-3 py-2">{{ __("Progress") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="(t, i) in report.look_ahead_tasks"
								:key="i"
								class="border-t border-ink-100"
							>
								<td class="px-3 py-2 text-ink-500 whitespace-nowrap">
									{{ fmtDate(t.due) }}
								</td>
								<td class="px-3 py-2 text-ink-900">{{ t.name }}</td>
								<td class="px-3 py-2"><StatusBadge :status="t.status" /></td>
								<td class="px-3 py-2 text-end tabular-nums text-ink-700">
									{{ t.progress }}%
								</td>
							</tr>
						</tbody>
					</table>
				</div>
				<div v-else class="text-xs text-ink-500 italic">
					{{ __("No tasks due in the look-ahead window.") }}
				</div>
			</section>

			<!-- Site photographs. A client progress report without photographs is a memo;
			     with them it's evidence of the work. -->
			<section class="report-section report-page-break mb-6">
				<h2 class="rpt-h2">{{ __("Site photographs") }}</h2>

				<!-- Say what the reader is looking at. A curated set that doesn't admit it's
				     curated reads as "this is all that happened". -->
				<div
					v-if="photos.length"
					class="flex flex-wrap items-center justify-between gap-2 mb-2.5"
				>
					<p class="text-[11px] text-ink-500">
						<template v-if="photosCurated">
							{{
								photoActivityCount === 1
									? __(
											"Showing {0} of {1} photographs — a spread across {2} activity recorded in this period.",
											[shownPhotos.length, photos.length, photoActivityCount]
									  )
									: __(
											"Showing {0} of {1} photographs — a spread across {2} activities recorded in this period.",
											[shownPhotos.length, photos.length, photoActivityCount]
									  )
							}}
						</template>
						<template v-else>
							{{
								photos.length === 1
									? __("{0} photograph recorded in this period.", [
											photos.length,
									  ])
									: __("{0} photographs recorded in this period.", [
											photos.length,
									  ])
							}}
						</template>
					</p>
					<button
						v-if="photos.length > photoCap"
						type="button"
						class="print:hidden text-[11px] text-brand-700 hover:underline"
						@click="showAllPhotos = !showAllPhotos"
					>
						{{
							showAllPhotos
								? __("Show a selection ({0})", [photoCap])
								: __("Show all {0}", [photos.length])
						}}
					</button>
				</div>

				<div
					v-if="shownPhotos.length"
					class="grid gap-2.5 photo-grid"
					:class="photoLayout.grid"
					:style="{ '--photo-cols': photoLayout.cols, '--photo-h': photoLayout.printH }"
				>
					<figure
						v-for="(p, i) in shownPhotos"
						:key="i"
						class="border border-ink-200 rounded-lg overflow-hidden bg-white"
					>
						<img
							v-if="p.url"
							:src="p.url"
							:alt="p.caption"
							class="w-full object-cover bg-ink-50"
							:class="photoLayout.img"
							loading="lazy"
						/>
						<div
							v-else
							class="w-full bg-ink-50 flex flex-col items-center justify-center gap-1 text-ink-400"
							:class="photoLayout.img"
						>
							<svg
								width="18"
								height="18"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="1.5"
								stroke-linecap="round"
								stroke-linejoin="round"
							>
								<path
									d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z"
								/>
								<circle cx="12" cy="13" r="3" />
							</svg>
							<span class="text-[10px]">{{ __("Photograph on file") }}</span>
						</div>
						<figcaption class="px-2 py-1.5 border-t border-ink-100">
							<div class="text-[10px] font-medium text-ink-800 truncate">
								{{ p.caption }}
							</div>
							<div class="text-[10px] text-ink-500 truncate">
								{{ fmtDate(p.taken_on)
								}}<template v-if="p.by"> · {{ p.by }}</template>
							</div>
						</figcaption>
					</figure>
				</div>
				<div v-else class="text-xs text-ink-500 italic">
					{{ __("No site photographs were recorded in this period.") }}
				</div>
			</section>

			<!-- Signature block. A client-issued document is a record; it needs
			     to say who stands behind it and be acknowledgeable. -->
			<section v-if="isClient" class="report-section report-signatures mt-8">
				<div class="grid grid-cols-1 md:grid-cols-3 gap-8">
					<div
						v-for="sig in [
							__('Prepared by'),
							__('Reviewed by'),
							__('Acknowledged by client'),
						]"
						:key="sig"
					>
						<div class="h-12 border-b border-ink-400"></div>
						<div class="text-[11px] text-ink-600 mt-1.5">{{ sig }}</div>
						<div class="text-[10px] text-ink-400">
							{{ __("Name · Signature · Date") }}
						</div>
					</div>
				</div>
			</section>

			<footer
				class="report-section mt-8 pt-4 border-t border-ink-200 text-[11px] text-ink-500"
			>
				<div class="flex items-center justify-between gap-4">
					<div>{{ __("Generated") }} {{ generatedOnLabel() }}</div>
					<div>{{ company.name }} · {{ project.code }}</div>
				</div>
				<!-- Attribution line closing the document. -->
				<div
					class="mt-3 pt-3 border-t border-ink-100 text-center text-[10px] text-ink-400"
				>
					{{ __("Generated using") }}
					<span class="font-semibold text-brand-600">BuildSuite</span>
				</div>
			</footer>
		</main>
	</div>
</template>

<style scoped>
.page-break-inside-avoid {
	page-break-inside: avoid;
}
@media print {
	.report-section {
		page-break-inside: avoid;
	}
	.report-section h2 {
		break-after: avoid-page;
	}
}
</style>

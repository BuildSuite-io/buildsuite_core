<script setup>
// Admin working dashboard inside the Desk shell (CLAUDE.md §12.4). NOT the AdminLanding
// at `/` — that one is Vue-styled with the workspace launcher + greeting. This is the
// denser Desk-styled overview accessed via "Browse all workspaces" from a landing, or
// the legacy `/` redirect.

import { computed, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import StatusBadge from "@/components/StatusBadge.vue";
import UserAvatar from "@/components/UserAvatar.vue";
import WorkspaceIcon from "@/components/WorkspaceIcon.vue";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import { useActiveCompany } from "@/composables/useActiveCompany";
import { fmtCompactINR } from "@/utils/format";
import { getHomeDashboard } from "@/data/homeDashboardApi";
import { __ } from "@/utils/translate";

// One live aggregate read backs the whole overview (api.home.get_home_dashboard).
const activeCompany = useActiveCompany();
const dash = ref(null);
const loading = ref(true);
async function load() {
	loading.value = true;
	try {
		dash.value = await getHomeDashboard();
	} finally {
		loading.value = false;
	}
}
onMounted(load);
// Reload when the switcher changes — the dashboard is scoped to the working company.
watch(activeCompany, load);
const kpis = computed(() => dash.value?.kpis || {});
const rootProjects = computed(() => dash.value?.projects || []);
const pendingScos = computed(() => dash.value?.pending_scos || []);
const inProgressTasks = computed(() => dash.value?.tasks_in_progress || []);

// The persona's own tiles (api.home: snapshot, cta, alerts). The server picks them for the user's
// persona (or its home kind), shows 0 for money the user may not read, and sends the text translated.
const snapshot = computed(() => dash.value?.snapshot || []);
const alerts = computed(() => dash.value?.alerts || []);
const cta = computed(() => dash.value?.cta || null);

// tone → icon chip classes, shared by snapshot tiles and alert cards.
const TONE = {
	brand: "bg-brand-50 text-brand-700",
	info: "bg-info-50 text-info-700",
	success: "bg-success-50 text-success-700",
	warning: "bg-warning-50 text-warning-700",
	danger: "bg-danger-50 text-danger-700",
	muted: "bg-ink-50 text-ink-400",
};
function toneClass(t) {
	return TONE[t] || TONE.brand;
}
function tileValue(m) {
	return m.format === "currency" ? fmtCompactINR(m.value) : m.value;
}

// Schedule tone → progress-bar color, resolved server-side (same convention as Projects list).
const TONE_BAR = { danger: "bg-danger-500", warning: "bg-warning-500", success: "bg-success-500" };
function progressBarColor(p) {
	return TONE_BAR[p.tone] || "bg-success-500";
}

const breadcrumbs = [{ label: __("BuildSuite Core"), to: "/" }, { label: __("Dashboard") }];
</script>

<template>
	<DeskPage
		:title="__('Dashboard')"
		:subtitle="__('Operations overview · live')"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<RouterLink
				to="/tasks/new"
				class="text-xs px-2 py-1 border border-ink-200 bg-white hover:bg-ink-50"
				style="border-radius: 2px"
				>{{ __("+ New Task") }}</RouterLink
			>
			<RouterLink to="/projects/new" class="desk-save-btn">{{
				__("+ New Project")
			}}</RouterLink>
		</template>

		<!-- The persona's snapshot + call to action -->
		<div v-if="snapshot.length || cta" class="grid grid-cols-1 lg:grid-cols-3 gap-3 mb-3">
			<section
				v-if="snapshot.length"
				data-test="dashboard-snapshot"
				class="bg-white border border-ink-200 overflow-hidden"
				:class="cta ? 'lg:col-span-2' : 'lg:col-span-3'"
				style="border-radius: 2px"
			>
				<div class="px-3 py-2 bg-ink-50 border-b border-ink-200">
					<h2 class="text-[11px] font-semibold uppercase tracking-wider text-ink-700">
						{{ __("Today's snapshot") }}
					</h2>
				</div>
				<div class="grid grid-cols-2 sm:grid-cols-4">
					<component
						:is="m.to ? RouterLink : 'div'"
						v-for="m in snapshot"
						:key="m.label"
						:to="m.to || undefined"
						data-test="dashboard-snapshot-tile"
						class="flex items-center gap-2.5 px-3 py-2.5 border-ink-100 sm:border-e sm:last:border-e-0"
						:class="m.to ? 'hover:bg-brand-50' : ''"
					>
						<div
							class="w-8 h-8 flex items-center justify-center flex-shrink-0"
							style="border-radius: 2px"
							:class="toneClass(m.tone)"
						>
							<WorkspaceIcon :slug="m.slug" :size="16" />
						</div>
						<div class="min-w-0">
							<div
								class="text-base font-semibold text-ink-900 tabular-nums leading-tight"
							>
								{{ tileValue(m) }}
							</div>
							<div
								class="text-[10px] uppercase tracking-wider text-ink-500 font-medium leading-tight mt-0.5"
							>
								{{ m.label }}
							</div>
						</div>
					</component>
				</div>
			</section>

			<RouterLink
				v-if="cta"
				:to="cta.to"
				data-test="dashboard-cta"
				class="bg-brand-50 hover:bg-brand-100 border border-brand-100 px-3 py-2.5 flex items-start gap-2.5 group"
				:class="snapshot.length ? '' : 'lg:col-span-3'"
				style="border-radius: 2px"
			>
				<div
					class="w-8 h-8 bg-brand-100 text-brand-700 flex items-center justify-center flex-shrink-0"
					style="border-radius: 2px"
				>
					<WorkspaceIcon :slug="cta.slug" :size="16" />
				</div>
				<div class="flex-1 min-w-0">
					<div class="text-sm font-semibold text-ink-900">{{ cta.title }}</div>
					<div class="text-[11px] text-ink-600 mt-0.5 leading-snug">{{ cta.sub }}</div>
					<div
						class="mt-2 inline-flex items-center gap-1 text-xs font-medium text-brand-700 group-hover:text-brand-800"
					>
						{{ cta.cta }}
						<span aria-hidden="true" class="inline-block rtl:-scale-x-100">→</span>
					</div>
				</div>
			</RouterLink>
		</div>

		<!-- The persona's alerts -->
		<div v-if="alerts.length" class="grid grid-cols-1 md:grid-cols-3 gap-3 mb-4">
			<RouterLink
				v-for="a in alerts"
				:key="a.key"
				:to="a.to"
				data-test="dashboard-alert"
				class="bg-white border border-ink-200 hover:border-brand-400 px-3 py-2 flex items-center gap-2.5 group"
				style="border-radius: 2px"
			>
				<div
					class="w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0"
					:class="toneClass(a.tone)"
				>
					<WorkspaceIcon :slug="a.slug" :size="16" />
				</div>
				<div class="flex-1 min-w-0">
					<div class="text-xs font-semibold text-ink-900 truncate">{{ a.title }}</div>
					<div class="text-[11px] text-ink-500 mt-0.5 truncate">{{ a.sub }}</div>
				</div>
				<div
					class="text-xs text-brand-700 group-hover:text-brand-800 font-medium flex-shrink-0"
				>
					{{ __("View") }}
					<span aria-hidden="true" class="inline-block rtl:-scale-x-100">→</span>
				</div>
			</RouterLink>
		</div>

		<!-- KPI strip — Desk-tight, 4 cards -->
		<div class="grid grid-cols-2 md:grid-cols-4 gap-2 mb-4">
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Active projects") }}
				</div>
				<div class="text-base font-semibold text-ink-900 mt-0.5">
					{{ kpis.active_projects ?? "—" }}
				</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Open tasks") }}
				</div>
				<div class="text-base font-semibold text-ink-900 mt-0.5">
					{{ kpis.open_tasks ?? "—" }}
				</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Pending SCOs") }}
				</div>
				<div class="text-base font-semibold text-warning-700 mt-0.5">
					{{ kpis.pending_scos ?? "—" }}
				</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Total order book") }}
				</div>
				<div class="text-base font-semibold text-ink-900 mt-0.5 tabular-nums">
					{{ fmtCompactINR(kpis.total_order_book || 0) }}
				</div>
			</div>
		</div>

		<!-- Projects + side panels — Desk density, no shadows, sharp corners -->
		<div class="grid grid-cols-1 lg:grid-cols-3 gap-3">
			<!-- Active projects (span 2) -->
			<div
				class="lg:col-span-2 bg-white border border-ink-200 overflow-hidden"
				style="border-radius: 2px"
			>
				<div
					class="px-3 py-2 bg-ink-50 border-b border-ink-200 flex items-center justify-between"
				>
					<h2 class="text-[11px] font-semibold uppercase tracking-wider text-ink-700">
						{{ __("Active projects") }}
					</h2>
					<DeskLink to="/projects" class="text-xs">{{ __("See all →") }}</DeskLink>
				</div>
				<div>
					<RouterLink
						v-for="(p, idx) in rootProjects"
						:key="p.id"
						:to="`/projects/${p.id}`"
						class="flex items-center gap-3 px-3 py-2 border-b border-ink-100 last:border-b-0 hover:bg-brand-50"
						:class="idx % 2 === 1 ? 'bg-[#FAFBFC]' : 'bg-white'"
					>
						<div class="flex-1 min-w-0">
							<div class="flex items-center gap-2 flex-wrap">
								<span class="text-sm text-ink-900">{{ p.name }}</span>
								<StatusBadge :status="p.status" />
							</div>
							<div class="text-[11px] text-ink-500 mt-0.5">
								{{ p.client }} · {{ fmtCompactINR(p.budget) }}
							</div>
						</div>
						<div class="w-32 flex-shrink-0">
							<div class="flex items-center gap-2">
								<div
									class="flex-1 h-1 bg-ink-100 overflow-hidden"
									style="border-radius: 2px"
								>
									<div
										class="h-full"
										:class="progressBarColor(p)"
										:style="`width:${p.progress}%`"
									></div>
								</div>
								<span class="text-[11px] text-ink-700 tabular-nums w-8 text-end"
									>{{ p.progress }}%</span
								>
							</div>
						</div>
						<UserAvatar :user-id="p.pm" size="xs" />
					</RouterLink>
					<div
						v-if="!rootProjects.length"
						class="px-3 py-6 text-center text-xs text-ink-400"
					>
						{{ __("No projects yet.") }}
					</div>
				</div>
			</div>

			<!-- Side panels -->
			<div class="space-y-3">
				<div
					class="bg-white border border-ink-200 overflow-hidden"
					style="border-radius: 2px"
				>
					<div class="px-3 py-2 bg-ink-50 border-b border-ink-200">
						<h2
							class="text-[11px] font-semibold uppercase tracking-wider text-ink-700"
						>
							{{ __("Pending SCOs") }}
						</h2>
					</div>
					<div>
						<RouterLink
							v-for="(s, idx) in pendingScos"
							:key="s.id"
							to="/sco"
							class="block px-3 py-2 border-b border-ink-100 last:border-b-0 hover:bg-brand-50"
							:class="idx % 2 === 1 ? 'bg-[#FAFBFC]' : 'bg-white'"
						>
							<div class="text-xs text-ink-900 truncate">{{ s.title }}</div>
							<div class="text-[10px] text-ink-500 mt-0.5 font-mono">
								{{ s.id }} · {{ fmtCompactINR(s.impact) }}
							</div>
						</RouterLink>
						<div
							v-if="!pendingScos.length"
							class="px-3 py-5 text-center text-xs text-ink-400"
						>
							{{ __("No pending SCOs") }}
						</div>
					</div>
				</div>

				<div
					class="bg-white border border-ink-200 overflow-hidden"
					style="border-radius: 2px"
				>
					<div class="px-3 py-2 bg-ink-50 border-b border-ink-200">
						<h2
							class="text-[11px] font-semibold uppercase tracking-wider text-ink-700"
						>
							{{ __("Tasks in progress") }}
						</h2>
					</div>
					<div>
						<RouterLink
							v-for="(t, idx) in inProgressTasks"
							:key="t.id"
							:to="`/tasks/${t.id}`"
							class="block px-3 py-2 border-b border-ink-100 last:border-b-0 hover:bg-brand-50"
							:class="idx % 2 === 1 ? 'bg-[#FAFBFC]' : 'bg-white'"
						>
							<div class="text-xs text-ink-900 truncate">{{ t.name }}</div>
							<div class="flex items-center justify-between mt-1">
								<span class="text-[10px] text-ink-500 tabular-nums"
									>{{ t.progress }}%</span
								>
								<UserAvatar :user-id="t.assignee" size="xs" />
							</div>
						</RouterLink>
						<div
							v-if="!inProgressTasks.length"
							class="px-3 py-5 text-center text-xs text-ink-400"
						>
							{{ __("No tasks in progress") }}
						</div>
					</div>
				</div>
			</div>
		</div>
	</DeskPage>
</template>

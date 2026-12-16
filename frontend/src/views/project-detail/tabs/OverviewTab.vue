<script setup>
import { ref, computed } from "vue";
import { RouterLink } from "vue-router";
import { useDataStore } from "@/stores";
import StatusBadge from "@/components/StatusBadge.vue";
import UserAvatar from "@/components/UserAvatar.vue";
import { fmtDate, fmtCompactINR } from "@/utils/format";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { usePermissions } from "@/composables/usePermissions";
import { useReportAccess } from "@/composables/useReportAccess";
import { __ } from "@/utils/translate";

const { canEdit } = usePermissions();
const { canOpenReport } = useReportAccess();

const props = defineProps({
	project: { type: Object, required: true },
	pmName: { type: String, default: "" },
	activeBoq: { type: Object, default: null },
	actualExpense: { type: Number, default: null },
	projectReports: { type: Array, default: () => [] },
	delayedDays: { type: Number, default: 0 },
	scheduleSummary: { type: Object, default: null },
	progressBarColor: { type: Function, required: true },
});

const emit = defineEmits(["edit"]);

// The Progress Report is the one in-app report (its own project-scoped route). Every other
// tile links to the report in its owning workspace with `?project=<id>` so the report opens
// pre-filtered to this project — the report-view renderer seeds filters from the URL query,
// Delay Analysis reads route.query.project, and the finance P&L is project-scoped. Tiles with
// no report yet (cost-vs-budget) fall through to the /reports/<slug> stub, still project-carrying.
function reportLink(rt) {
	const project = props.project?.id;
	if (rt.routeName === "project-progress-report") {
		return {
			name: "project-progress-report",
			params: { id: project },
			query: { period: "weekly" },
		};
	}
	if (rt.to) {
		return { ...rt.to, query: { ...(rt.to.query || {}), project } };
	}
	return { path: `/reports/${rt.slug}`, query: { project } };
}

// A tile for a gated bespoke report (`reportRoute`) shows only to whoever may open it.
const openableReports = computed(() =>
	props.projectReports.filter((r) => !r.reportRoute || canOpenReport(r.reportRoute))
);

// S271 — four tiles show by default (fills the two-column grid); the `more` tiles sit
// behind Show more.
const reportsShowMore = ref(false);
const visibleReports = computed(() =>
	reportsShowMore.value ? openableReports.value : openableReports.value.filter((r) => !r.more)
);

const store = useDataStore();

function plannedCost() {
	if (props.activeBoq) return props.activeBoq.totals?.planned || 0;
	return props.project?.budget || 0;
}
// Actual = expense booked on the project in the ledger (matches the finance reports).
function actualCost() {
	return props.actualExpense ?? 0;
}
function costDeviation() {
	return actualCost() - plannedCost();
}
function costDeviationPct() {
	return plannedCost() ? (costDeviation() / plannedCost()) * 100 : 0;
}
function deviationColor(pct) {
	if (Math.abs(pct) < 0.5) return "text-ink-500";
	return pct > 0 ? "text-danger-700" : "text-success-700";
}
</script>

<template>
	<div class="pt-5">
		<!-- Summary strip -->
		<div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
			<!-- Client -->
			<div class="bg-white border border-ink-200 p-3.5" style="border-radius: 8px">
				<div class="flex items-center gap-2">
					<svg
						class="w-4 h-4 text-ink-600"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('building-2')"
					/>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Client") }}
					</div>
				</div>
				<div class="text-sm text-ink-900 font-medium mt-1.5 truncate">
					<bdi>{{ project.client || "—" }}</bdi>
				</div>
			</div>

			<!-- Actual vs Planned -->
			<div class="bg-white border border-ink-200 p-3.5" style="border-radius: 8px">
				<div class="flex items-center gap-2">
					<svg
						class="w-4 h-4 text-ink-600"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('wallet')"
					/>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Actual vs Planned") }}
					</div>
				</div>
				<div class="flex items-baseline gap-1 mt-1.5 tabular-nums">
					<span class="text-base font-semibold text-ink-900">{{
						fmtCompactINR(actualCost())
					}}</span>
					<span class="text-xs text-ink-400">/ {{ fmtCompactINR(plannedCost()) }}</span>
				</div>
				<div
					class="text-[11px] mt-1 tabular-nums"
					:class="deviationColor(costDeviationPct())"
				>
					<span class="font-medium"
						>{{ costDeviation() > 0 ? "+" : ""
						}}{{ fmtCompactINR(Math.abs(costDeviation())) }}</span
					>
					<span class="ms-0.5"
						>({{ costDeviationPct() > 0 ? "+" : ""
						}}{{ costDeviationPct().toFixed(1) }}%)</span
					>
					<span class="text-ink-400 ms-0.5">{{
						costDeviationPct() > 0 ? __("over") : __("under")
					}}</span>
				</div>
			</div>

			<!-- Progress + delayed -->
			<div class="bg-white border border-ink-200 p-3.5" style="border-radius: 8px">
				<div class="flex items-center gap-2">
					<svg
						class="w-4 h-4 text-ink-600"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('chart-line')"
					/>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Progress") }}
					</div>
				</div>
				<div class="flex items-center gap-2 mt-1.5">
					<div
						class="flex-1 h-1.5 bg-ink-100 overflow-hidden"
						style="border-radius: 999px"
					>
						<div
							class="h-full"
							:class="progressBarColor(project)"
							:style="`width:${project.progress}%`"
						></div>
					</div>
					<span class="text-sm text-ink-900 font-semibold tabular-nums"
						>{{ project.progress }}%</span
					>
				</div>
				<div v-if="delayedDays > 0" class="text-[11px] text-danger-700 font-medium mt-1">
					{{ __("Delayed by {0}d", [delayedDays]) }}
				</div>
				<div
					v-else-if="project.progress >= 100"
					class="text-[11px] text-success-700 font-medium mt-1"
				>
					{{ __("Completed") }}
				</div>
				<div v-else class="text-[11px] text-success-700 font-medium mt-1">
					{{ __("On track") }}
				</div>
			</div>

			<!-- Timeline -->
			<div class="bg-white border border-ink-200 p-3.5" style="border-radius: 8px">
				<div class="flex items-center gap-2">
					<svg
						class="w-4 h-4 text-ink-600"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('calendar')"
					/>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Timeline") }}
					</div>
				</div>
				<div class="text-xs text-ink-900 font-medium mt-1.5 tabular-nums">
					{{ fmtDate(project.startDate) }} <span class="bidi-arrow">→</span>
					{{ fmtDate(project.endDate) }}
				</div>
				<div v-if="scheduleSummary" class="text-[11px] text-ink-500 mt-1 tabular-nums">
					{{ __("{0}d total", [scheduleSummary.totalDays]) }} ·
					{{ __("{0}d remaining", [scheduleSummary.remainingDays]) }}
				</div>
			</div>
		</div>

		<!-- Two-column main / sidebar layout -->
		<div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
			<!-- Main column (span 2) -->
			<div class="lg:col-span-2 space-y-4">
				<section
					class="bg-white border border-ink-200 overflow-hidden"
					style="border-radius: 10px"
				>
					<header
						class="px-5 py-3 bg-gradient-to-r from-brand-50 to-white border-b border-ink-100 flex items-center gap-2"
					>
						<svg
							class="w-4 h-4 text-ink-600"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="1.8"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
							v-html="getWorkspaceIconPath('clipboard-list')"
						/>
						<h3 class="text-sm font-semibold text-ink-900">
							{{ __("About this project") }}
						</h3>
					</header>
					<div class="p-5">
						<p class="text-sm text-ink-800 leading-relaxed whitespace-pre-wrap">
							{{ project.description || __("No description provided yet.") }}
						</p>
					</div>
				</section>

				<section
					class="bg-white border border-ink-200 overflow-hidden"
					style="border-radius: 10px"
				>
					<header
						class="px-5 py-3 bg-gradient-to-r from-info-50 to-white border-b border-ink-100 flex items-center gap-2"
					>
						<svg
							class="w-4 h-4 text-ink-600"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="1.8"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
							v-html="getWorkspaceIconPath('chart-line')"
						/>
						<h3 class="text-sm font-semibold text-ink-900">{{ __("Reports") }}</h3>
						<span class="text-[11px] text-ink-500 tabular-nums">{{
							openableReports.length
						}}</span>
					</header>
					<div class="p-4">
						<!-- S270 — the Progress Report (primary) is an action, distinguished by a
										 brand tint rather than a larger control. -->
						<div class="grid grid-cols-1 md:grid-cols-2 gap-2">
							<RouterLink
								v-for="rt in visibleReports"
								:key="rt.slug"
								:to="reportLink(rt)"
								class="border p-2.5 flex items-center gap-2.5 transition-colors group"
								:class="
									rt.primary
										? 'bg-brand-50 border-brand-300 hover:bg-brand-100'
										: 'bg-white border-ink-200 hover:border-brand-400 hover:bg-brand-50'
								"
								style="border-radius: 8px"
								:title="__(rt.desc)"
							>
								<span
									class="w-7 h-7 rounded-md flex items-center justify-center flex-shrink-0 transition-colors"
									:class="
										rt.primary
											? 'bg-brand-600 text-white'
											: 'bg-ink-50 group-hover:bg-brand-50 text-ink-600 group-hover:text-brand-700'
									"
								>
									<svg
										class="w-4 h-4"
										viewBox="0 0 24 24"
										fill="none"
										stroke="currentColor"
										stroke-width="1.8"
										stroke-linecap="round"
										stroke-linejoin="round"
										aria-hidden="true"
										v-html="getWorkspaceIconPath(rt.icon)"
									/>
								</span>
								<span
									class="text-sm font-medium truncate transition-colors"
									:class="
										rt.primary
											? 'text-ink-900'
											: 'text-ink-900 group-hover:text-brand-700'
									"
									>{{ __(rt.label) }}</span
								>
								<span
									v-if="rt.primary"
									class="bidi-arrow ms-auto text-brand-700 text-sm flex-shrink-0 group-hover:translate-x-0.5 transition-transform"
									>→</span
								>
							</RouterLink>
						</div>
						<div class="border-t border-ink-100 mt-3 pt-2.5">
							<button
								type="button"
								class="text-xs text-brand-700 hover:underline"
								@click="reportsShowMore = !reportsShowMore"
							>
								{{ reportsShowMore ? __("Show less ▴") : __("Show more ▾") }}
							</button>
						</div>
					</div>
				</section>
			</div>

			<!-- Sidebar (span 1) -->
			<div class="space-y-4">
				<section
					class="bg-white border border-ink-200 overflow-hidden"
					style="border-radius: 10px"
				>
					<header
						class="px-4 py-3 bg-gradient-to-r from-brand-50 to-white border-b border-ink-100 flex items-center gap-2"
					>
						<svg
							class="w-4 h-4 text-ink-600"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="1.8"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
							v-html="getWorkspaceIconPath('hr')"
						/>
						<h3 class="text-sm font-semibold text-ink-900">
							{{ __("Project Manager") }}
						</h3>
					</header>
					<div class="p-4 flex items-center gap-3">
						<template v-if="project.pm">
							<UserAvatar :user-id="project.pm" size="md" />
							<div class="min-w-0 flex-1">
								<div class="text-sm font-semibold text-ink-900 truncate">
									{{
										pmName || store.teamMember(project.pm)?.name || project.pm
									}}
								</div>
								<div class="text-[11px] text-ink-500 truncate">
									{{ project.pm }}
								</div>
							</div>
						</template>
						<div v-else class="text-sm text-ink-500">
							{{ __("No project manager assigned.") }}
						</div>
					</div>
				</section>

				<section
					class="bg-white border border-ink-200 overflow-hidden"
					style="border-radius: 10px"
				>
					<header
						class="px-4 py-3 bg-gradient-to-r from-ink-50 to-white border-b border-ink-100 flex items-center gap-2"
					>
						<svg
							class="w-4 h-4 text-ink-600"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="1.8"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
							v-html="getWorkspaceIconPath('tag')"
						/>
						<h3 class="text-sm font-semibold text-ink-900">
							{{ __("Project details") }}
						</h3>
						<button
							v-if="canEdit('project')"
							type="button"
							class="ms-auto text-[11px] text-brand-700 hover:text-brand-800 font-medium"
							@click="emit('edit')"
						>
							{{ __("Edit") }}
						</button>
					</header>
					<dl class="divide-y divide-ink-100">
						<div class="flex items-center justify-between px-4 py-2.5 text-xs">
							<dt class="text-ink-500 font-medium">{{ __("Status") }}</dt>
							<dd><StatusBadge :status="project.status" /></dd>
						</div>
						<div class="flex items-center justify-between px-4 py-2.5 text-xs">
							<dt class="text-ink-500 font-medium">{{ __("Priority") }}</dt>
							<dd><StatusBadge :status="project.priority" /></dd>
						</div>
						<div class="flex items-center justify-between px-4 py-2.5 text-xs">
							<dt class="text-ink-500 font-medium">{{ __("Category") }}</dt>
							<dd class="text-ink-800">{{ project.type || "—" }}</dd>
						</div>
						<div class="flex items-center justify-between px-4 py-2.5 text-xs">
							<dt class="text-ink-500 font-medium">{{ __("Project Type") }}</dt>
							<dd class="text-ink-800">{{ project.projectType || "—" }}</dd>
						</div>
						<div
							v-if="store.isMultiCompany && project.company"
							class="flex items-center justify-between px-4 py-2.5 text-xs"
						>
							<dt class="text-ink-500 font-medium">{{ __("Company") }}</dt>
							<dd class="flex items-center gap-1.5 text-ink-800 min-w-0">
								<span
									v-if="store.companyById(project.company)"
									:class="store.companyById(project.company).color"
									class="w-2 h-2 flex-shrink-0"
									style="border-radius: 999px"
								></span>
								<span class="truncate">{{
									store.companyById(project.company)?.shortName ||
									project.company
								}}</span>
							</dd>
						</div>
						<div class="flex items-center justify-between px-4 py-2.5 text-xs">
							<dt class="text-ink-500 font-medium">{{ __("Location") }}</dt>
							<dd class="text-ink-800 truncate ms-2">
								{{ project.location || "—" }}
							</dd>
						</div>
						<div class="flex items-center justify-between px-4 py-2.5 text-xs">
							<dt class="text-ink-500 font-medium">{{ __("Project ID") }}</dt>
							<dd class="text-ink-800 font-mono">{{ project.code }}</dd>
						</div>
						<div class="flex items-center justify-between px-4 py-2.5 text-xs">
							<dt class="text-ink-500 font-medium">{{ __("Created") }}</dt>
							<dd class="text-ink-700 tabular-nums">
								{{ fmtDate(project.createdAt) }}
							</dd>
						</div>
					</dl>
				</section>
			</div>
		</div>
	</div>
</template>

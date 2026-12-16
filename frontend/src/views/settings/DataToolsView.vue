<script setup>
// Data Tools — Settings sub-page. Preserves the Export / Reset actions that
// used to live on the old single-page SettingsView (Session 19 work). Adds a
// localStorage-key inspector so reviewers can see exactly what the prototype
// persists (and what's NOT persisted — blob URLs, role pref under its own key).

import { useDataStore } from "@/stores";
import { useConfirm } from "@/composables/useConfirm";
import { RouterLink } from "vue-router";
import DeskPage from "@/components/desk/DeskPage.vue";
import { __ } from "@/utils/translate";

const store = useDataStore();
const confirmDialog = useConfirm();

async function resetData() {
	const ok = await confirmDialog({
		title: __("Reset all data"),
		message: __(
			"Reset all data to initial seed values?\n\nAny projects, tasks, SCOs, attachments, and stage plannings you created will be lost. Role and active-company preferences are preserved (they live under separate localStorage keys)."
		),
		confirmLabel: __("Reset"),
		destructive: true,
	});
	if (!ok) return;
	store.resetAll();
	location.reload();
}

function exportData() {
	// Full payload — every slice that's part of saveToStorage. Useful as a
	// diagnostic dump too.
	const payload = {
		exportedAt: new Date().toISOString(),
		activeRole: store.role,
		activeCompany: store.activeCompany,
		companies: store.companies,
		user: store.user,
		team: store.team,
		projects: store.projects,
		workPackages: store.workPackages,
		tasks: store.tasks,
		taskProgressEntries: store.taskProgressEntries,
		stagePlannings: store.stagePlannings,
		attachments: store.attachments,
		scos: store.scos,
		rateMaster: store.rateMaster,
		rateHistory: store.rateHistory,
		boqs: store.boqs,
		boqGroups: store.boqGroups,
		boqItems: store.boqItems,
		boqSubItems: store.boqSubItems,
	};
	const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
	const url = URL.createObjectURL(blob);
	const a = document.createElement("a");
	a.href = url;
	a.download = `buildsuite-data-${Date.now()}.json`;
	a.click();
	URL.revokeObjectURL(url);
}

const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Settings"), to: "/settings" },
	{ label: __("Data Tools") },
];
</script>

<template>
	<DeskPage
		:title="__('Data Tools')"
		:subtitle="__('Prototype dataset · export · reset · localStorage inspector')"
		:breadcrumbs="breadcrumbs"
	>
		<div class="max-w-3xl">
			<section class="mb-5">
				<h2 class="text-[11px] font-semibold uppercase tracking-wider text-ink-700">
					{{ __("Persistence model") }}
				</h2>
				<hr class="border-0 border-t border-ink-200 mt-1 mb-3" />
				<div
					class="bg-white border border-ink-200 px-4 py-3 text-xs text-ink-700 leading-relaxed"
					style="border-radius: 2px"
				>
					<p class="mb-2">
						{{ __("All domain data lives in your browser's") }}
						<code
							class="bg-ink-50 px-1 py-0.5 border border-ink-200"
							style="border-radius: 2px"
							>localStorage</code
						>
						{{
							__(
								"— no backend, no API. Created projects, tasks, SCOs, BOQs, attachments, and stage plannings persist across reloads in"
							)
						}}
						<em>{{ __("this browser only") }}</em
						>.
					</p>
					<p class="mb-2">{{ __("Three independent keys:") }}</p>
					<ul class="space-y-1 ms-4 list-disc">
						<li>
							<code
								class="bg-ink-50 px-1 py-0.5 border border-ink-200"
								style="border-radius: 2px"
								>buildsuite:data:v1</code
							>
							{{ __("— full domain payload (rehydrated by store.hydrate()).") }}
						</li>
						<li>
							<code
								class="bg-ink-50 px-1 py-0.5 border border-ink-200"
								style="border-radius: 2px"
								>buildsuite:role</code
							>
							{{
								__(
									"— active role (separate so resetAll() preserves UI preference)."
								)
							}}
						</li>
						<li>
							<code
								class="bg-ink-50 px-1 py-0.5 border border-ink-200"
								style="border-radius: 2px"
								>buildsuite:company</code
							>
							{{ __("— active company (same independent-persistence pattern).") }}
						</li>
					</ul>
					<p class="mt-2 text-ink-500 italic">
						{{ __("Attachment file bytes live as") }}
						<code
							class="bg-ink-50 px-1 py-0.5 border border-ink-200"
							style="border-radius: 2px"
							>blob:</code
						>
						{{
							__(
								"URLs in the renderer process — session-only, lost on tab close (per §13.3 items 13 + 26)."
							)
						}}
					</p>
				</div>
			</section>

			<section class="mb-5">
				<h2 class="text-[11px] font-semibold uppercase tracking-wider text-ink-700">
					{{ __("Export") }}
				</h2>
				<hr class="border-0 border-t border-ink-200 mt-1 mb-3" />
				<div class="bg-white border border-ink-200 px-4 py-3" style="border-radius: 2px">
					<p class="text-xs text-ink-600 mb-3">
						{{
							__(
								"Download the full payload as JSON — useful for sharing a snapshot with the dev team or attaching to a bug report. Includes every slice from saveToStorage plus the active role + company."
							)
						}}
					</p>
					<button
						type="button"
						@click="exportData"
						class="text-xs px-2 py-1 border border-ink-200 bg-white hover:bg-ink-50"
						style="border-radius: 2px"
					>
						{{ __("Export as JSON") }}
					</button>
				</div>
			</section>

			<section>
				<h2 class="text-[11px] font-semibold uppercase tracking-wider text-ink-700">
					{{ __("Reset") }}
				</h2>
				<hr class="border-0 border-t border-ink-200 mt-1 mb-3" />
				<div class="bg-white border border-ink-200 px-4 py-3" style="border-radius: 2px">
					<p class="text-xs text-ink-600 mb-3">
						{{ __("Wipe") }}
						<code
							class="bg-ink-50 px-1 py-0.5 border border-ink-200"
							style="border-radius: 2px"
							>buildsuite:data:v1</code
						>
						{{
							__(
								"and re-hydrate from seed. Role / active-company preferences survive (separate keys). Useful when seed data has been updated and you want to pick up the new shape."
							)
						}}
					</p>
					<button
						type="button"
						@click="resetData"
						class="text-xs px-2 py-1 border border-ink-200 bg-white hover:bg-ink-50"
						style="border-radius: 2px; color: #b91c1c"
					>
						{{ __("Reset all data") }}
					</button>
				</div>
			</section>
		</div>
	</DeskPage>
</template>

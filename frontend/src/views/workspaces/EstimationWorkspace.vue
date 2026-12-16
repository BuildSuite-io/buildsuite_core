<script setup>
// Estimation workspace — date + title, BOQ shortcut, and a "Setup" group.
// Setup has Rate Master + Assembly for now (Estimate Templates come later).

import { computed } from "vue";
import WorkspaceShortcut from "@/components/WorkspaceShortcut.vue";
import WorkspaceRecordsSection from "@/components/workspaces/WorkspaceRecordsSection.vue";
import WorkspaceReportsSection from "@/components/workspaces/WorkspaceReportsSection.vue";
import { __, currentLang } from "@/utils/translate";
import { LATN_DATE } from "@/utils/format";

const today = computed(() =>
	new Date().toLocaleDateString(currentLang(), {
		...LATN_DATE,
		weekday: "long",
		month: "short",
		day: "numeric",
	})
);

const ESTIMATES = [
	{ to: "/boq", icon: "chart-bar", label: "BOQ", cap: "boq" },
	// Estimators and QSs have no Sales workspace, and whoever prices an offer takes the enquiry
	// it starts from.
	{ to: "/leads", icon: "users", label: "Leads", cap: "lead" },
	// Quotations and Tenders moved to the Sales workspace. An estimate still
	// raises one ("Create bid from this estimate" on an approved BOQ).
];
const SETUP = [
	{
		to: "/rate-master",
		icon: "tag",
		label: "Rate Master",
		description: "Price book for materials, labour, and equipment.",
		cap: "rateMaster",
	},
	{
		to: "/assembly",
		icon: "layout-grid",
		label: "Assembly",
		description: "Rate-analysis recipes built from rate-master resources.",
		cap: "assembly",
	},
	{
		to: "/estimate-template",
		icon: "file-text",
		label: "Estimate Template",
		description: "Reusable BOQ skeletons of assemblies and resources.",
		cap: "estimateTemplate",
	},
	// Payment Term Templates moved to the Sales workspace alongside Quotations
	// and Tenders, the records that load a payment schedule.
];
</script>

<template>
	<div class="bg-white min-h-full">
		<div class="max-w-6xl mx-auto px-6 py-8">
			<div class="mb-6">
				<div class="text-xs text-ink-500 mb-1">{{ today }}</div>
				<h1 class="text-2xl font-semibold text-ink-900">{{ __("Estimation") }}</h1>
			</div>

			<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 mb-8">
				<WorkspaceShortcut
					v-for="sc in ESTIMATES"
					:key="sc.to"
					:to="sc.to"
					:icon="sc.icon"
					:label="__(sc.label)"
					:cap="sc.cap"
				/>
			</div>

			<h2 class="text-[11px] font-semibold uppercase tracking-wider text-ink-700 mb-2">
				{{ __("Setup") }}
			</h2>
			<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
				<WorkspaceShortcut
					v-for="sc in SETUP"
					:key="sc.to"
					:to="sc.to"
					:icon="sc.icon"
					:label="__(sc.label)"
					:description="__(sc.description)"
					:cap="sc.cap"
				/>
			</div>

			<WorkspaceRecordsSection workspace="estimation" />

			<WorkspaceReportsSection workspace="estimation" />
		</div>
	</div>
</template>

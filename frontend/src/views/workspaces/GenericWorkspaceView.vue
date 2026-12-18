<script setup>
// The landing page of a workspace that has no page of its own (SDK 1.13): typically one an
// installed app adds as a BuildSuite Workspace record. It shows what every workspace page shows,
// from the workspace's records: its title and description, its shortcuts, its Records and Reports
// groups (Workspace Setting), and the workspace slots (workspaces.top, workspace.<slug>.top,
// workspace.<slug>.shortcuts.after, workspace.<slug>.bottom), so an app fills it without a page.
//
// Opened at /workspaces/<slug>, which is also where a workspace with no route, or a route the app
// has no page for, leads. The router lets in only someone who can see the workspace.
import { computed } from "vue";
import { RouterLink } from "vue-router";
import WorkspaceShortcutsSection from "@/components/workspaces/WorkspaceShortcutsSection.vue";
import WorkspaceSlot from "@/components/workspaces/WorkspaceSlot.vue";
import WorkspaceRecordsSection from "@/components/workspaces/WorkspaceRecordsSection.vue";
import WorkspaceReportsSection from "@/components/workspaces/WorkspaceReportsSection.vue";
import { useDataStore } from "@/stores";
import { __, currentLang } from "@/utils/translate";
import { LATN_DATE } from "@/utils/format";

const props = defineProps({
	slug: { type: String, required: true },
});

const store = useDataStore();
const info = computed(() => store.workspaceInfo(props.slug));
// The workspace list loads on boot; until then (or for a slug the user can't see) say so.
const missing = computed(() => store.workspaces.length > 0 && !info.value);

const today = computed(() =>
	new Date().toLocaleDateString(currentLang(), {
		...LATN_DATE,
		weekday: "long",
		month: "short",
		day: "numeric",
	})
);
</script>

<template>
	<div class="bg-white min-h-full" data-test="generic-workspace">
		<div class="max-w-6xl mx-auto px-6 py-8">
			<div v-if="missing" class="py-16 text-center" data-test="generic-workspace-missing">
				<p class="text-sm text-ink-600">{{ __("This workspace is not available.") }}</p>
				<RouterLink
					to="/home"
					class="mt-3 inline-block text-sm text-brand-700 hover:underline"
				>
					{{ __("Go to My Work") }}
				</RouterLink>
			</div>

			<template v-else>
				<div class="mb-6">
					<div class="text-xs text-ink-500 mb-1">{{ today }}</div>
					<h1
						class="text-2xl font-semibold text-ink-900"
						data-test="generic-workspace-title"
					>
						{{ info ? __(info.name) : "" }}
					</h1>
					<p v-if="info?.desc" class="mt-1 text-sm text-ink-500">{{ __(info.desc) }}</p>
				</div>

				<WorkspaceSlot :workspace="slug" position="top" />
				<WorkspaceShortcutsSection :workspace="slug" />
				<WorkspaceRecordsSection :workspace="slug" />
				<WorkspaceReportsSection :workspace="slug" />
				<WorkspaceSlot :workspace="slug" position="bottom" />
			</template>
		</div>
	</div>
</template>

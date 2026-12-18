<script setup>
// The shortcut tiles at the top of a workspace page, from the BuildSuite Workspace Shortcut
// records (api.workspace_setting.get_workspace_shortcuts). The server returns only the tiles the
// user may open (read on the DocType behind each route, or the report's roles), so this renders
// what it gets: the main grid first, then one headed group per `section` (e.g. "Setup"), in the
// order the records give. An external URL opens in a new tab.
//
// Core seeds each workspace's tiles; a site edits them in Workspace Setting, and another app adds
// or hides them through its hooks.py (buildsuite_workspace_shortcuts).
import { computed, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";
import WorkspaceShortcut from "@/components/WorkspaceShortcut.vue";
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import { workspaceSlotContext } from "@/components/workspaces/workspaceSlotContext";
import { slotsFor } from "@/sdk/registry";
import TileGridSkeleton from "@/components/workspaces/TileGridSkeleton.vue";
import { getWorkspaceShortcuts } from "@/data/workspaceSettingApi";
import { useDataStore } from "@/stores";
import { __ } from "@/utils/translate";

const props = defineProps({
	workspace: { type: String, required: true },
	// A group title over the main grid (Project Finance shows its tiles as "Records").
	heading: { type: String, default: "" },
	// Shown, with a Configure link for an admin, when the user gets no tile at all.
	emptyText: { type: String, default: "" },
	// How many placeholder tiles to show while loading.
	skeletonCount: { type: Number, default: 3 },
});
const emit = defineEmits(["loaded"]);

const store = useDataStore();
const shortcuts = ref([]);
const loaded = ref(false);

onMounted(async () => {
	try {
		shortcuts.value = (await getWorkspaceShortcuts(props.workspace)) || [];
	} catch {
		shortcuts.value = [];
	} finally {
		loaded.value = true;
		emit("loaded", shortcuts.value);
	}
});

// Slot "workspace.<slug>.shortcuts.after": after the shortcut groups, with the workspace's slot
// props plus `shortcuts`, the tiles this user sees (SDK 1.10).
const afterSlot = computed(() => `workspace.${props.workspace}.shortcuts.after`);
const hasAfter = computed(() => slotsFor(afterSlot.value).length > 0);
const slotContext = computed(() => ({
	...workspaceSlotContext(store, props.workspace),
	shortcuts: shortcuts.value,
}));

const main = computed(() => shortcuts.value.filter((s) => !s.section));
// Headed groups, in the order their first tile comes.
const sections = computed(() => {
	const out = [];
	for (const s of shortcuts.value) {
		if (!s.section) continue;
		let group = out.find((g) => g.title === s.section);
		if (!group) out.push((group = { title: s.section, tiles: [] }));
		group.tiles.push(s);
	}
	return out;
});
</script>

<template>
	<div v-if="!loaded || shortcuts.length || emptyText || hasAfter">
		<div v-if="!loaded">
			<TileGridSkeleton :count="skeletonCount" />
		</div>
		<div
			v-else-if="shortcuts.length"
			data-test="workspace-shortcuts"
			:data-workspace="workspace"
		>
			<template v-if="main.length">
				<template v-if="heading">
					<h2
						class="text-[11px] font-semibold uppercase tracking-wider text-ink-700 mb-2"
					>
						{{ heading }}
					</h2>
					<div class="border-t border-ink-200 mb-3"></div>
				</template>
				<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
					<WorkspaceShortcut
						v-for="(sc, i) in main"
						:key="`m-${i}-${sc.label}`"
						:icon="sc.icon"
						:label="sc.label"
						:description="sc.description"
						:to="sc.external ? null : sc.route"
						:href="sc.external ? sc.route : null"
						:external="sc.external"
					/>
				</div>
			</template>
			<div v-for="group in sections" :key="group.title" class="mt-8">
				<h2 class="text-[11px] font-semibold uppercase tracking-wider text-ink-700 mb-2">
					{{ __(group.title) }}
				</h2>
				<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
					<WorkspaceShortcut
						v-for="(sc, i) in group.tiles"
						:key="`s-${i}-${sc.label}`"
						:icon="sc.icon"
						:label="sc.label"
						:description="sc.description"
						:to="sc.external ? null : sc.route"
						:href="sc.external ? sc.route : null"
						:external="sc.external"
					/>
				</div>
			</div>
		</div>
		<div
			v-else-if="emptyText"
			class="bg-white border border-ink-200 px-4 py-6 text-center"
			style="border-radius: 8px"
		>
			<div class="text-sm text-ink-500 mb-1">{{ emptyText }}</div>
			<RouterLink
				v-if="store.isAdmin"
				to="/settings/workspaces"
				class="text-xs text-brand-700 hover:underline"
			>
				{{ __("Configure shortcuts") }} <span class="bidi-arrow">→</span>
			</RouterLink>
		</div>
		<ExtensionSlot
			v-if="loaded"
			:name="afterSlot"
			:context="slotContext"
			wrapper-class="mt-5"
		/>
	</div>
</template>

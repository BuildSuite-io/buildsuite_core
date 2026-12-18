<script setup>
// Extension SDK slots on a workspace landing page (SDK 1.10). Installed apps add widgets (counts,
// pending approvals, charts) to a Core workspace with sdk.slots.add(name, Component):
//
//   top     "workspaces.top" (every workspace), then "workspace.<slug>.top", under the title
//   bottom  "workspace.<slug>.bottom", after the page's last group
//
// (The shortcut grid has its own, "workspace.<slug>.shortcuts.after", in WorkspaceShortcutsSection.)
// Each component gets the props { workspace, label, access, route }: the slug, the workspace's
// label, the user's access hint on it (full, read, approve, ...) and its route. Nothing renders
// when no app fills the slot.
import { computed } from "vue";
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import { useDataStore } from "@/stores";
import { workspaceSlotContext } from "@/components/workspaces/workspaceSlotContext";

const props = defineProps({
	workspace: { type: String, required: true },
	position: { type: String, required: true, validator: (v) => ["top", "bottom"].includes(v) },
});

const store = useDataStore();
const context = computed(() => workspaceSlotContext(store, props.workspace));
</script>

<template>
	<template v-if="position === 'top'">
		<ExtensionSlot name="workspaces.top" :context="context" wrapper-class="mb-5" />
		<ExtensionSlot
			:name="`workspace.${workspace}.top`"
			:context="context"
			wrapper-class="mb-5"
		/>
	</template>
	<ExtensionSlot
		v-else
		:name="`workspace.${workspace}.bottom`"
		:context="context"
		wrapper-class="mt-8"
	/>
</template>

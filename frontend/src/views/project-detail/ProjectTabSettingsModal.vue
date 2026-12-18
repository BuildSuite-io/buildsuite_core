<script setup>
// ⋯ menu > Page tabs: this project's override of the site tab template, a three-state choice per
// tab (default / show / hide). The page keeps the overrides and applies what this saves.
import { ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { useDataStore } from "@/stores";
import { PROJECT_TABS } from "@/data/projectTabs";
import { setProjectTabOverrides } from "@/data/projectSettingsApi";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

const props = defineProps({
	project: { type: Object, required: true },
	tabOverrides: { type: Object, default: () => ({}) },
	subprojectsEnabled: { type: Boolean, default: false },
});
const emit = defineEmits(["saved"]);
const tabSettingsOpen = defineModel("tabSettingsOpen", { type: Boolean, default: false });

const store = useDataStore();
const tabChoices = ref({});
const savingTabs = ref(false);
function tabChoiceOf(id) {
	const own = props.tabOverrides[id];
	return own === true ? "show" : own === false ? "hide" : "default";
}
// Each time the dialog opens, every tab starts on the project's current choice.
watch(tabSettingsOpen, (open) => {
	if (!open) return;
	const c = {};
	for (const t of PROJECT_TABS) c[t.id] = tabChoiceOf(t.id);
	tabChoices.value = c;
});
async function saveTabSettings() {
	savingTabs.value = true;
	const overrides = {};
	for (const t of PROJECT_TABS) {
		const c = tabChoices.value[t.id];
		if (c === "show") overrides[t.id] = true;
		else if (c === "hide") overrides[t.id] = false;
	}
	try {
		emit("saved", (await setProjectTabOverrides(props.project.id, overrides)) || {});
		tabSettingsOpen.value = false;
		showToast(__("Project tabs updated"), "success");
	} catch (e) {
		showToast(e.message || __("Could not update tabs"), "error");
	} finally {
		savingTabs.value = false;
	}
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="tabSettingsOpen"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6"
			@click.self="tabSettingsOpen = false"
		>
			<div
				class="bg-white border border-ink-200 w-full max-w-md shadow-xl flex flex-col"
				style="border-radius: 12px"
				@click.stop
			>
				<header
					class="px-4 py-3 border-b border-ink-200 flex items-center justify-between"
				>
					<h2 class="text-sm font-semibold text-ink-900">{{ __("Page tabs") }}</h2>
					<button
						type="button"
						class="text-ink-400 hover:text-ink-900"
						:aria-label="__('Close')"
						@click="tabSettingsOpen = false"
					>
						✕
					</button>
				</header>

				<div class="px-4 py-3">
					<p class="text-xs text-ink-600 mb-3">
						{{ __("Which tabs this project shows. Leave a tab on") }}
						<strong>{{ __("Default") }}</strong> {{ __("and it follows") }}
						<RouterLink
							v-if="store.isAdmin"
							to="/settings/project"
							class="text-brand-600 hover:underline"
							>{{ __("Project Settings") }}</RouterLink
						><span v-else>{{ __("the site template") }}</span
						>.
					</p>
					<div class="border border-ink-200 rounded-lg overflow-hidden">
						<div
							v-for="(t, i) in PROJECT_TABS"
							:key="t.id"
							class="flex items-center gap-3 px-3 py-2.5"
							:class="i ? 'border-t border-ink-100' : ''"
						>
							<div class="flex-1 min-w-0">
								<div class="text-sm text-ink-900">{{ __(t.label) }}</div>
								<div
									v-if="t.id === 'subprojects' && !subprojectsEnabled"
									class="text-[11px] text-warning-700 mt-0.5"
								>
									{{ __("Hidden anyway until this is a parent project.") }}
								</div>
							</div>
							<div
								class="flex-shrink-0 flex rounded-md border border-ink-200 overflow-hidden"
							>
								<button
									v-for="opt in [
										{
											k: 'default',
											label: store.siteProjectTabVisible(t.id)
												? __('Default (shown)')
												: __('Default (hidden)'),
										},
										{ k: 'show', label: __('Show') },
										{ k: 'hide', label: __('Hide') },
									]"
									:key="opt.k"
									type="button"
									class="text-[11px] px-2 py-1 whitespace-nowrap border-s border-ink-200 first:border-s-0"
									:class="
										tabChoices[t.id] === opt.k
											? 'bg-brand-600 text-white'
											: 'bg-white text-ink-600 hover:bg-ink-50'
									"
									@click="tabChoices[t.id] = opt.k"
								>
									{{ opt.label }}
								</button>
							</div>
						</div>
					</div>
				</div>

				<footer
					class="px-4 py-3 border-t border-ink-200 flex items-center justify-end gap-2"
				>
					<button
						type="button"
						class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
						@click="tabSettingsOpen = false"
					>
						{{ __("Cancel") }}
					</button>
					<button
						type="button"
						class="text-xs desk-save-btn"
						:disabled="savingTabs"
						:class="{ 'opacity-50 cursor-not-allowed': savingTabs }"
						@click="saveTabSettings"
					>
						{{ savingTabs ? __("Saving…") : __("Save") }}
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>

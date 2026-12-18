<script setup>
// Workspace Setting: what each workspace page shows, plus the site-wide sidebar setting. Admin /
// BSA only.
//
//   Sidebar        site-wide: show the ERPNext section in the side panel
//   Workspaces     one entry per BuildSuite Workspace record (Equipment, and any workspace an app
//                  or the site adds, included); the selected one's panel has three groups, in the
//                  order the page shows them:
//                    Shortcuts  the tiles at the top (BuildSuite Workspace Shortcut records)
//                    Reports    the Reports group (a Report, or a page in the app)
//                    Records    the Records group (DocTypes opened in the generic list)
//
// Every edit stays local until Save changes, which saves each workspace with changes (and the
// sidebar setting) and reports a failure per workspace. Rows from Core (Standard) or another app
// can be turned off and reordered; only the app's uninstall removes an app's row.

import { ref, computed, onMounted, reactive } from "vue";
import { useRouter } from "vue-router";
import { useDataStore } from "@/stores";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";
import {
	getWorkspaceSettings,
	setWorkspaceReports,
	setWorkspaceDoctypes,
	setWorkspaceShortcuts,
	setErpnextNavEnabled,
} from "@/data/workspaceSettingApi";
import { WORKSPACE_ICON_NAMES, iconNameForEditing } from "@/utils/workspaceIcons";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import WorkspaceIcon from "@/components/WorkspaceIcon.vue";

const store = useDataStore();
const router = useRouter();

const workspaces = ref([]); // [{ slug, label, group }]
// Per workspace: { shortcuts: [...], reports: [...], records: [...] }, as edited.
const data = reactive({});
// Per workspace: the JSON of what was last saved, to tell which ones have changes.
const saved = reactive({});
const activeSlug = ref("");
const loading = ref(true);
const saving = ref(false);
const showErpnextNav = ref(false);
const savedErpnextNav = ref(false);

const EXTERNAL = "External URL";

// A report row is either a Report (picker) or a Page (an in-app route). One kind per row, so
// only one destination is ever sent.
function toReportRow(r) {
	const route = (r.route || "").trim();
	return {
		label: r.label || "",
		kind: route || !r.report ? "page" : "report",
		report: route ? "" : r.report || "",
		route,
		icon: r.icon || "",
		description: r.description || "",
	};
}
function fromReportRow(r) {
	return {
		label: r.label,
		report: r.kind === "report" ? r.report : "",
		route: r.kind === "page" ? r.route : "",
		icon: r.icon,
		description: r.description,
	};
}

function snapshot(slug) {
	return JSON.stringify(data[slug] || {});
}

// Rows show Core icon names; a legacy emoji icon is shown (and, once saved, stored) as its name.
const withIconName = (row) => ({ ...row, icon: iconNameForEditing(row.icon) });

function hydrateOne(slug, res) {
	data[slug] = {
		shortcuts: (res?.shortcuts?.[slug] || []).map((s) => withIconName(s)),
		reports: (res?.reports?.[slug] || []).map((r) => withIconName(toReportRow(r))),
		records: (res?.doctypes?.[slug] || []).map((r) => withIconName(r)),
	};
	saved[slug] = snapshot(slug);
}

async function load() {
	loading.value = true;
	try {
		const res = await getWorkspaceSettings();
		workspaces.value = res?.workspaces || [];
		for (const w of workspaces.value) hydrateOne(w.slug, res);
		showErpnextNav.value = savedErpnextNav.value = !!res?.show_erpnext_nav;
		if (!workspaces.value.some((w) => w.slug === activeSlug.value))
			activeSlug.value = workspaces.value[0]?.slug || "";
	} catch (err) {
		showToast(err.message || __("Failed to load settings"), "error");
	} finally {
		loading.value = false;
	}
}

const active = computed(() => data[activeSlug.value] || null);
const activeLabel = computed(
	() => workspaces.value.find((w) => w.slug === activeSlug.value)?.label || __("Workspace")
);
const isDirty = (slug) => !!data[slug] && snapshot(slug) !== saved[slug];
const dirtySlugs = computed(() => workspaces.value.map((w) => w.slug).filter(isDirty));
const navDirty = computed(() => showErpnextNav.value !== savedErpnextNav.value);
const hasChanges = computed(() => dirtySlugs.value.length > 0 || navDirty.value);

function counts(slug) {
	const d = data[slug];
	return d ? [d.shortcuts.length, d.reports.length, d.records.length] : [0, 0, 0];
}

function move(arr, i, delta) {
	const j = i + delta;
	if (j < 0 || j >= arr.length) return;
	const [row] = arr.splice(i, 1);
	arr.splice(j, 0, row);
}

// A row from Core's seed or from another app: kept (turn it off instead), and an app's row is
// the app's to change.
const isLocked = (s) => !!s.app;
const canRemove = (s) => !s.app && !s.is_standard;

function addShortcut() {
	active.value.shortcuts.push({
		name: "",
		label: "",
		link_type: "Route",
		route: "",
		url: "",
		icon: "file-text",
		description: "",
		section: "",
		enabled: true,
		app: "",
		is_standard: false,
	});
}
function addReport() {
	active.value.reports.push({
		label: "",
		kind: "report",
		report: "",
		route: "",
		icon: "file-text",
		description: "",
	});
}
function addRecord() {
	active.value.records.push({ label: "", doctype: "", icon: "file-text", description: "" });
}

// The first problem with a workspace's rows, or "".
function problem(slug) {
	const d = data[slug];
	const badShortcut = d.shortcuts.find(
		(s) =>
			!s.app &&
			(!(s.label || "").trim() ||
				!((s.link_type === EXTERNAL ? s.url : s.route) || "").trim())
	);
	if (badShortcut) return __("Every shortcut needs a label and a route or URL.");
	if (
		d.shortcuts.some(
			(s) => !s.app && s.link_type === EXTERNAL && !/^https?:\/\/\S+$/i.test(s.url.trim())
		)
	)
		return __("A shortcut's URL must start with http:// or https://.");
	if (
		d.shortcuts.some(
			(s) => !s.app && s.link_type !== EXTERNAL && !(s.route || "").trim().startsWith("/")
		)
	)
		return __("A shortcut's route must start with /.");
	if (d.reports.some((r) => !(r.kind === "report" ? r.report : (r.route || "").trim())))
		return __("Every report needs a report or a page.");
	if (d.records.some((r) => !(r.doctype || "").trim()))
		return __("Every record needs a DocType.");
	return "";
}

async function save() {
	if (saving.value || !hasChanges.value) return;
	saving.value = true;
	const failed = [];
	try {
		if (navDirty.value) {
			try {
				const res = await setErpnextNavEnabled(showErpnextNav.value);
				savedErpnextNav.value = showErpnextNav.value = !!res.show_erpnext_nav;
				store.showErpnextNav = showErpnextNav.value; // reflect in the sidebar now
			} catch (err) {
				failed.push(`${__("Sidebar")}: ${err.message || __("Failed to save")}`);
			}
		}
		const done = [];
		for (const slug of dirtySlugs.value) {
			const label = workspaces.value.find((w) => w.slug === slug)?.label || slug;
			const why = problem(slug);
			if (why) {
				failed.push(`${label}: ${why}`);
				continue;
			}
			const d = data[slug];
			const before = JSON.parse(saved[slug] || "{}");
			try {
				if (JSON.stringify(d.shortcuts) !== JSON.stringify(before.shortcuts))
					await setWorkspaceShortcuts(slug, d.shortcuts);
				if (JSON.stringify(d.reports) !== JSON.stringify(before.reports))
					await setWorkspaceReports(slug, d.reports.map(fromReportRow));
				if (JSON.stringify(d.records) !== JSON.stringify(before.records))
					await setWorkspaceDoctypes(slug, d.records);
				done.push(slug);
			} catch (err) {
				failed.push(`${label}: ${err.message || __("Failed to save")}`);
			}
		}
		// Reload what was saved (new rows get their names); a workspace that failed keeps its edits.
		if (done.length) {
			const res = await getWorkspaceSettings();
			for (const slug of done) hydrateOne(slug, res);
		}
		if (failed.length) showToast(failed.join(" · "), "error");
		else showToast(__("Changes saved"));
	} catch (err) {
		showToast(err.message || __("Failed to save"), "error");
	} finally {
		saving.value = false;
	}
}

function discard() {
	if (!hasChanges.value) return;
	load();
}

const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Settings"), to: "/settings" },
	{ label: __("Workspace Setting") },
];

onMounted(() => {
	if (!store.isAdmin && !store.isBSA) {
		router.replace("/settings");
		return;
	}
	load();
});
</script>

<template>
	<DeskPage
		:title="__('Workspace Setting')"
		:subtitle="__('Shortcuts, reports and records on each workspace page')"
		:breadcrumbs="breadcrumbs"
	>
		<DeskForm>
			<template #action-bar>
				<DeskActionBar
					save-label="Save changes"
					cancel-label="Discard changes"
					:saving="saving"
					:can-save="hasChanges"
					:show-cancel="hasChanges"
					@save="save"
					@cancel="discard"
				>
					<template #left>
						<span
							v-if="hasChanges"
							class="text-xs text-warning-700 flex items-center gap-1.5"
							data-test="ws-unsaved"
						>
							<span class="w-1.5 h-1.5 rounded-full bg-warning-500"></span>
							{{ __("Unsaved changes") }}
						</span>
					</template>
				</DeskActionBar>
			</template>

			<div v-if="loading" class="py-12 text-center text-sm text-ink-500">
				{{ __("Loading…") }}
			</div>

			<template v-else>
				<!-- Site-wide: not tied to a workspace. -->
				<DeskSection id="sidebar" :title="__('Sidebar')" :cols="1">
					<label class="flex items-start gap-3 py-1 text-sm cursor-pointer">
						<input
							v-model="showErpnextNav"
							type="checkbox"
							class="mt-0.5 accent-brand-600"
							data-test="ws-erpnext-nav"
						/>
						<span>
							<span class="text-ink-900 font-medium">{{
								__("Show ERPNext navigation in sidebar")
							}}</span>
							<span class="block text-[11px] text-ink-500 mt-0.5">
								{{
									__(
										"For everyone. The ERPNext workspaces still exist when this is off; only their section in the sidebar is hidden."
									)
								}}
							</span>
						</span>
					</label>
				</DeskSection>

				<section class="mb-6">
					<h3 class="desk-section-title">{{ __("Workspaces") }}</h3>
					<hr class="desk-divider" />

					<!-- Phones: pick the workspace from a list. -->
					<div class="lg:hidden mb-4">
						<label class="block text-[11px] text-ink-500 mb-1" for="ws-picker">
							{{ __("Workspace") }}
						</label>
						<DeskSelect id="ws-picker" v-model="activeSlug" data-test="ws-picker">
							<option v-for="w in workspaces" :key="w.slug" :value="w.slug">
								{{ __(w.label) }}{{ isDirty(w.slug) ? " •" : "" }}
							</option>
						</DeskSelect>
					</div>

					<div class="grid grid-cols-1 lg:grid-cols-[13rem_minmax(0,1fr)] gap-6">
						<!-- Wide screens: the workspaces on the start side. -->
						<nav class="hidden lg:block" :aria-label="__('Workspaces')">
							<p
								class="flex justify-end px-2.5 mb-1 text-[10px] text-ink-400"
								data-test="ws-count-legend"
							>
								{{ __("Shortcuts · Reports · Records") }}
							</p>
							<ul class="space-y-0.5">
								<li v-for="w in workspaces" :key="w.slug">
									<button
										type="button"
										class="w-full flex items-center gap-2 px-2.5 py-1.5 text-sm text-start rounded-md transition-colors"
										:class="
											activeSlug === w.slug
												? 'bg-brand-50 text-brand-700 font-medium'
												: 'text-ink-700 hover:bg-ink-50'
										"
										:aria-current="activeSlug === w.slug ? 'true' : undefined"
										:data-test="`ws-tab-${w.slug}`"
										@click="activeSlug = w.slug"
									>
										<span class="flex-1 min-w-0 truncate">{{
											__(w.label)
										}}</span>
										<span
											v-if="isDirty(w.slug)"
											class="w-1.5 h-1.5 rounded-full bg-warning-500 shrink-0"
											:title="__('Unsaved changes')"
										></span>
										<span
											class="text-[10px] text-ink-400 tabular-nums shrink-0"
											:title="
												__(
													'{0} shortcuts, {1} reports, {2} records',
													counts(w.slug)
												)
											"
											>{{ counts(w.slug).join(" · ") }}</span
										>
									</button>
								</li>
							</ul>
						</nav>

						<div v-if="active" class="min-w-0" data-test="ws-panel">
							<!-- Shortcuts -->
							<div class="mb-8">
								<h4 class="text-sm font-semibold text-ink-900">
									{{ __("Shortcuts") }}
								</h4>
								<p class="text-xs text-ink-500 mt-0.5 mb-3">
									{{
										__(
											"The tiles at the top of the page. Each person sees those they may open."
										)
									}}
								</p>
								<div
									class="hidden md:grid grid-cols-[minmax(0,1.3fr)_minmax(0,1.6fr)_9rem_minmax(0,0.8fr)_3rem_5.5rem] gap-2 px-2 pb-1 text-[11px] text-ink-500 border-b border-ink-100"
								>
									<span>{{ __("Label") }}</span>
									<span>{{ __("Opens") }}</span>
									<span>{{ __("Icon") }}</span>
									<span>{{ __("Group") }}</span>
									<span>{{ __("On") }}</span>
									<span></span>
								</div>
								<div
									v-for="(s, i) in active.shortcuts"
									:key="s.name || `new-${i}`"
									class="grid grid-cols-2 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1.6fr)_9rem_minmax(0,0.8fr)_3rem_5.5rem] gap-2 p-2 border-b border-ink-100 items-start"
									:class="{ 'opacity-60': !s.enabled }"
									data-test="ws-shortcut-row"
								>
									<div class="space-y-1 col-span-2 md:col-span-1">
										<span class="md:sr-only text-[11px] text-ink-500">{{
											__("Label")
										}}</span>
										<DeskInput
											v-model="s.label"
											:disabled="isLocked(s)"
											:placeholder="__('Label')"
											data-test="ws-shortcut-label"
										/>
										<DeskInput
											v-model="s.description"
											:disabled="isLocked(s)"
											:placeholder="__('Caption (optional)')"
										/>
										<div v-if="s.app || s.is_standard" class="flex gap-1">
											<span
												v-if="s.app"
												class="text-[9px] px-1 py-0.5 bg-brand-50 text-brand-700 font-medium uppercase tracking-wider rounded-sm"
												:title="
													__(
														'Added by the {0} app; removed when the app is uninstalled.',
														[s.app]
													)
												"
												>{{ s.app }}</span
											>
											<span
												v-if="s.is_standard"
												class="text-[9px] px-1 py-0.5 bg-ink-100 text-ink-600 font-medium uppercase tracking-wider rounded-sm"
												:title="
													__(
														'Shipped with BuildSuite. Turn it off instead of removing it.'
													)
												"
												>{{ __("Standard") }}</span
											>
										</div>
									</div>
									<div class="space-y-1 col-span-2 md:col-span-1">
										<span class="md:sr-only text-[11px] text-ink-500">{{
											__("Opens")
										}}</span>
										<DeskSelect
											v-model="s.link_type"
											:disabled="isLocked(s)"
											:aria-label="__('Link type')"
										>
											<option value="Route">
												{{ __("Page in the app") }}
											</option>
											<option value="External URL">
												{{ __("External URL") }}
											</option>
										</DeskSelect>
										<DeskInput
											v-if="s.link_type === EXTERNAL"
											v-model="s.url"
											:disabled="isLocked(s)"
											placeholder="https://"
											:aria-label="__('URL')"
										/>
										<DeskInput
											v-else
											v-model="s.route"
											:disabled="isLocked(s)"
											placeholder="/projects"
											:aria-label="__('Route')"
											data-test="ws-shortcut-route"
										/>
									</div>
									<div>
										<span class="md:sr-only text-[11px] text-ink-500">{{
											__("Icon")
										}}</span>
										<div class="flex items-center gap-1.5">
											<span
												class="w-8 h-8 rounded-md bg-ink-50 text-ink-600 flex items-center justify-center shrink-0"
											>
												<WorkspaceIcon
													:slug="s.icon || 'app'"
													:size="16"
												/>
											</span>
											<DeskInput
												v-model="s.icon"
												:disabled="isLocked(s)"
												list="ws-icon-names"
												:aria-label="__('Icon')"
											/>
										</div>
									</div>
									<div>
										<span class="md:sr-only text-[11px] text-ink-500">{{
											__("Group")
										}}</span>
										<DeskInput
											v-model="s.section"
											:disabled="isLocked(s)"
											:placeholder="__('Main')"
											:aria-label="__('Group')"
										/>
									</div>
									<label class="flex items-center gap-2 md:justify-center pt-2">
										<input
											v-model="s.enabled"
											type="checkbox"
											class="accent-brand-600"
											:aria-label="__('Shown')"
										/>
										<span class="md:sr-only text-xs text-ink-700">{{
											__("Shown")
										}}</span>
									</label>
									<div class="flex items-center gap-0.5 md:justify-end pt-1">
										<button
											type="button"
											class="w-7 h-7 text-ink-500 hover:text-ink-800 hover:bg-ink-50 rounded disabled:opacity-30"
											:disabled="i === 0"
											:aria-label="__('Move up')"
											:title="__('Move up')"
											@click="move(active.shortcuts, i, -1)"
										>
											↑
										</button>
										<button
											type="button"
											class="w-7 h-7 text-ink-500 hover:text-ink-800 hover:bg-ink-50 rounded disabled:opacity-30"
											:disabled="i === active.shortcuts.length - 1"
											:aria-label="__('Move down')"
											:title="__('Move down')"
											@click="move(active.shortcuts, i, 1)"
										>
											↓
										</button>
										<button
											type="button"
											class="w-7 h-7 text-ink-500 hover:text-danger-600 hover:bg-ink-50 rounded disabled:opacity-30 disabled:hover:text-ink-500"
											:disabled="!canRemove(s)"
											:aria-label="__('Remove')"
											:title="
												canRemove(s)
													? __('Remove')
													: __(
															'Turn it off instead: it comes with BuildSuite or an app.'
													  )
											"
											@click="active.shortcuts.splice(i, 1)"
										>
											×
										</button>
									</div>
								</div>
								<p
									v-if="!active.shortcuts.length"
									class="py-4 text-center text-sm text-ink-400"
								>
									{{ __("No shortcuts on {0} yet.", [__(activeLabel)]) }}
								</p>
								<button
									type="button"
									class="mt-2 text-sm text-brand-600 hover:underline"
									data-test="ws-add-shortcut"
									@click="addShortcut"
								>
									{{ __("+ Add shortcut") }}
								</button>
							</div>

							<!-- Reports -->
							<div class="mb-8">
								<h4 class="text-sm font-semibold text-ink-900">
									{{ __("Reports") }}
								</h4>
								<p class="text-xs text-ink-500 mt-0.5 mb-3">
									{{
										__(
											"The Reports group: a report, or a page in the app. Each person sees those they may open."
										)
									}}
								</p>
								<div
									class="hidden md:grid grid-cols-[minmax(0,1.3fr)_minmax(0,1.6fr)_9rem_5.5rem] gap-2 px-2 pb-1 text-[11px] text-ink-500 border-b border-ink-100"
								>
									<span>{{ __("Label") }}</span>
									<span>{{ __("Opens") }}</span>
									<span>{{ __("Icon") }}</span>
									<span></span>
								</div>
								<div
									v-for="(r, i) in active.reports"
									:key="i"
									class="grid grid-cols-2 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1.6fr)_9rem_5.5rem] gap-2 p-2 border-b border-ink-100 items-start"
									data-test="ws-report-row"
								>
									<div class="space-y-1 col-span-2 md:col-span-1">
										<span class="md:sr-only text-[11px] text-ink-500">{{
											__("Label")
										}}</span>
										<DeskInput
											v-model="r.label"
											:placeholder="__('Label (defaults to the report)')"
											data-test="ws-report-label"
										/>
										<DeskInput
											v-model="r.description"
											:placeholder="__('Caption (optional)')"
										/>
									</div>
									<div class="space-y-1 col-span-2 md:col-span-1">
										<span class="md:sr-only text-[11px] text-ink-500">{{
											__("Opens")
										}}</span>
										<DeskSelect
											v-model="r.kind"
											:aria-label="__('Kind')"
											data-test="ws-report-kind"
										>
											<option value="report">{{ __("Report") }}</option>
											<option value="page">
												{{ __("Page in the app") }}
											</option>
										</DeskSelect>
										<DeskLinkPicker
											v-if="r.kind === 'report'"
											v-model="r.report"
											doctype="Report"
											:placeholder="__('Select report')"
											label-field="report_name"
											value-field="name"
											:search-fields="['report_name', 'name']"
											:page-length="20"
										/>
										<DeskInput
											v-else
											v-model="r.route"
											placeholder="/subcontractor-work-orders"
											:aria-label="__('Route')"
											data-test="ws-report-route"
										/>
									</div>
									<div>
										<span class="md:sr-only text-[11px] text-ink-500">{{
											__("Icon")
										}}</span>
										<div class="flex items-center gap-1.5">
											<span
												class="w-8 h-8 rounded-md bg-ink-50 text-ink-600 flex items-center justify-center shrink-0"
											>
												<WorkspaceIcon
													:slug="r.icon || 'file-text'"
													:size="16"
												/>
											</span>
											<DeskInput
												v-model="r.icon"
												list="ws-icon-names"
												:aria-label="__('Icon')"
											/>
										</div>
									</div>
									<div class="flex items-center gap-0.5 md:justify-end pt-1">
										<button
											type="button"
											class="w-7 h-7 text-ink-500 hover:text-ink-800 hover:bg-ink-50 rounded disabled:opacity-30"
											:disabled="i === 0"
											:aria-label="__('Move up')"
											:title="__('Move up')"
											@click="move(active.reports, i, -1)"
										>
											↑
										</button>
										<button
											type="button"
											class="w-7 h-7 text-ink-500 hover:text-ink-800 hover:bg-ink-50 rounded disabled:opacity-30"
											:disabled="i === active.reports.length - 1"
											:aria-label="__('Move down')"
											:title="__('Move down')"
											@click="move(active.reports, i, 1)"
										>
											↓
										</button>
										<button
											type="button"
											class="w-7 h-7 text-ink-500 hover:text-danger-600 hover:bg-ink-50 rounded"
											:aria-label="__('Remove')"
											:title="__('Remove')"
											@click="active.reports.splice(i, 1)"
										>
											×
										</button>
									</div>
								</div>
								<p
									v-if="!active.reports.length"
									class="py-4 text-center text-sm text-ink-400"
								>
									{{ __("No reports on {0} yet.", [__(activeLabel)]) }}
								</p>
								<button
									type="button"
									class="mt-2 text-sm text-brand-600 hover:underline"
									data-test="ws-add-report"
									@click="addReport"
								>
									{{ __("+ Add report") }}
								</button>
							</div>

							<!-- Records -->
							<div>
								<h4 class="text-sm font-semibold text-ink-900">
									{{ __("Records") }}
								</h4>
								<p class="text-xs text-ink-500 mt-0.5 mb-3">
									{{
										__(
											"The Records group: each opens the list of a DocType, with its own columns and filters."
										)
									}}
								</p>
								<div
									class="hidden md:grid grid-cols-[minmax(0,1.3fr)_minmax(0,1.6fr)_9rem_5.5rem] gap-2 px-2 pb-1 text-[11px] text-ink-500 border-b border-ink-100"
								>
									<span>{{ __("Label") }}</span>
									<span>{{ __("DocType") }}</span>
									<span>{{ __("Icon") }}</span>
									<span></span>
								</div>
								<div
									v-for="(r, i) in active.records"
									:key="i"
									class="grid grid-cols-2 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1.6fr)_9rem_5.5rem] gap-2 p-2 border-b border-ink-100 items-start"
								>
									<div class="space-y-1 col-span-2 md:col-span-1">
										<span class="md:sr-only text-[11px] text-ink-500">{{
											__("Label")
										}}</span>
										<DeskInput
											v-model="r.label"
											:placeholder="__('Tile title (defaults to DocType)')"
										/>
										<DeskInput
											v-model="r.description"
											:placeholder="__('Caption (optional)')"
										/>
									</div>
									<div class="col-span-2 md:col-span-1">
										<span class="md:sr-only text-[11px] text-ink-500">{{
											__("DocType")
										}}</span>
										<DeskLinkPicker
											v-model="r.doctype"
											doctype="DocType"
											:placeholder="__('Select DocType')"
											value-field="name"
											:search-fields="['name']"
											:page-length="20"
										/>
									</div>
									<div>
										<span class="md:sr-only text-[11px] text-ink-500">{{
											__("Icon")
										}}</span>
										<div class="flex items-center gap-1.5">
											<span
												class="w-8 h-8 rounded-md bg-ink-50 text-ink-600 flex items-center justify-center shrink-0"
											>
												<WorkspaceIcon
													:slug="r.icon || 'file-text'"
													:size="16"
												/>
											</span>
											<DeskInput
												v-model="r.icon"
												list="ws-icon-names"
												:aria-label="__('Icon')"
											/>
										</div>
									</div>
									<div class="flex items-center gap-0.5 md:justify-end pt-1">
										<button
											type="button"
											class="w-7 h-7 text-ink-500 hover:text-ink-800 hover:bg-ink-50 rounded disabled:opacity-30"
											:disabled="i === 0"
											:aria-label="__('Move up')"
											:title="__('Move up')"
											@click="move(active.records, i, -1)"
										>
											↑
										</button>
										<button
											type="button"
											class="w-7 h-7 text-ink-500 hover:text-ink-800 hover:bg-ink-50 rounded disabled:opacity-30"
											:disabled="i === active.records.length - 1"
											:aria-label="__('Move down')"
											:title="__('Move down')"
											@click="move(active.records, i, 1)"
										>
											↓
										</button>
										<button
											type="button"
											class="w-7 h-7 text-ink-500 hover:text-danger-600 hover:bg-ink-50 rounded"
											:aria-label="__('Remove')"
											:title="__('Remove')"
											@click="active.records.splice(i, 1)"
										>
											×
										</button>
									</div>
								</div>
								<p
									v-if="!active.records.length"
									class="py-4 text-center text-sm text-ink-400"
								>
									{{ __("No records on {0} yet.", [__(activeLabel)]) }}
								</p>
								<button
									type="button"
									class="mt-2 text-sm text-brand-600 hover:underline"
									@click="addRecord"
								>
									{{ __("+ Add record") }}
								</button>
							</div>
						</div>
					</div>
				</section>

				<datalist id="ws-icon-names">
					<option v-for="n in WORKSPACE_ICON_NAMES" :key="n" :value="n" />
				</datalist>
			</template>
		</DeskForm>
	</DeskPage>
</template>

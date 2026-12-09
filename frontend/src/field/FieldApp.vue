<script setup>
// BuildSuite Field shell (prototype SiteShell, S231/S493/S497). Deliberately minimal: a top bar
// with Back (or the logo on the home), the screen's title and the person's avatar. No search, no
// breadcrumb trail, no sidebar: the home's cards are the navigation. Back always goes to the level
// above (a fixed map), never through history.
//
// Not ported: the "pending sync" chip, which comes with offline entry; the Park button, as there
// is no Park in the live app; the prototype's demo role switcher.
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { FIELD_APP_NAME, FIELD_ROUTE, FULL_APP } from "./route";
import { useFieldHome } from "./useFieldHome";
import { projectName } from "./useProjectName";
import { toasts } from "@/utils/appToast";
import { getFrappeHost, logout } from "@/utils/session";
import { __ } from "@/utils/translate";

const route = useRoute();
const router = useRouter();
const { home, load: loadHome } = useFieldHome();
// Who is signed in (the avatar), and how many projects they have (Back from a project): a deep
// link may open on any screen, not only the home.
onMounted(() => {
	if (!home.value) loadHome();
});

const logo = `${import.meta.env.BASE_URL}buildsuite-logo.png`;
const me = computed(() => home.value?.me || null);

// A project's flows. The prototype names Material Issue "Material consumption" on the phone.
const FLOW_TITLES = {
	tasks: "My tasks",
	attendance: "Attendance",
	"request-material": "Material requests",
	deliveries: "Deliveries",
	consumption: "Material consumption",
	documents: "Documents",
	subcontractors: "Subcontractors",
};
// A form opened from its list (?new=1) has its own title.
const NEW_TITLES = {
	attendance: "Mark attendance",
	"request-material": "New material request",
	consumption: "New material consumption",
	subcontractors: "Record headcount",
	"field-petty-cash": "Request petty cash",
	"field-expenses": "New expense",
};
const SCREEN_TITLES = {
	"field-projects": "My projects",
	"field-task-progress": "Update progress",
	"field-receipt": "Confirm delivery",
	"field-receipt-new": "Unmatched delivery",
	"field-document": "Document",
	"field-petty-cash": "Petty cash",
	"field-expenses": "Expenses",
	"field-reviews": "To review",
	"field-my-tasks": "My tasks today",
};
const REVIEW_TITLES = {
	mr: "Review material request",
	stage: "Review stage plan",
	sco: "Review scope change",
	boq: "Review estimate",
	mb: "Review measurement book",
	expense: "Review expense",
	petty: "Review petty cash request",
};
const isNew = computed(() => route.query.new === "1");

const title = computed(() => {
	const n = route.name;
	const flow = route.params.flow;
	if (n === "field-home") return FIELD_APP_NAME;
	if (n === "field-project-home") return projectName(route.params.projectId) || __("Project");
	if (n === "field-flow" && isNew.value && NEW_TITLES[flow]) return __(NEW_TITLES[flow]);
	if (isNew.value && NEW_TITLES[n]) return __(NEW_TITLES[n]);
	if (n === "field-flow") return FLOW_TITLES[flow] ? __(FLOW_TITLES[flow]) : __("Project");
	if (n === "field-review") return __(REVIEW_TITLES[route.params.kind] || "Review");
	if (SCREEN_TITLES[n]) return __(SCREEN_TITLES[n]);
	return FIELD_APP_NAME;
});

// The level above: a fixed map, never a trail through history.
const backTo = computed(() => {
	const n = route.name;
	const pid = route.params.projectId ? encodeURIComponent(route.params.projectId) : "";
	if (n === "field-home") return null;
	if (isNew.value) return route.path; // from a new entry, back to its list
	if (n === "field-projects") return "/";
	if (n === "field-project-home") {
		// With one project the list opens it straight away, so Back goes home (never a trap).
		return (home.value?.projects?.count || 0) > 1 ? "/projects" : "/";
	}
	// Inside a documents folder, Back goes up one folder first.
	if (n === "field-flow" && route.params.flow === "documents" && route.query.folder) {
		return route.query.folder === "tasks"
			? `/p/${pid}/documents`
			: `/p/${pid}/documents?folder=tasks`;
	}
	if (n === "field-flow") return `/p/${pid}`;
	if (n === "field-reviews" || n === "field-my-tasks") return "/";
	if (n === "field-review") return "/review";
	if (n === "field-task-progress")
		return route.query.from === "today" ? "/tasks" : `/p/${pid}/tasks`;
	if (n === "field-receipt" || n === "field-receipt-new") return `/p/${pid}/deliveries`;
	if (n === "field-document") return `/p/${pid}/documents`;
	return "/";
});

const initials = computed(() => {
	const parts = (me.value?.full_name || "").trim().split(/\s+/).filter(Boolean);
	return (
		(parts[0]?.[0] || "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")
	).toUpperCase();
});
const avatarUrl = computed(() => {
	const raw = me.value?.image;
	if (!raw) return "";
	return raw.startsWith("/") ? `${getFrappeHost()}${raw}` : raw;
});

const menuOpen = ref(false);
function openFullApp() {
	menuOpen.value = false;
	window.location.href = `${getFrappeHost()}${FULL_APP.home}`;
}
</script>

<template>
	<div class="min-h-screen bg-ink-50">
		<div class="field-col min-h-screen bg-white relative shadow-sm">
			<!-- top bar -->
			<header
				class="sticky top-0 z-40 bg-white border-b border-ink-100 h-14 flex items-center gap-2 px-3"
				style="padding-top: env(safe-area-inset-top, 0px); box-sizing: content-box"
			>
				<button
					v-if="backTo"
					type="button"
					class="w-11 h-11 -ml-1 flex items-center justify-center rounded-xl active:bg-ink-50 text-ink-700"
					:aria-label="__('Back')"
					@click="router.push(backTo)"
				>
					<svg
						width="22"
						height="22"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="2"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
					>
						<path d="M15 18l-6-6 6-6" />
					</svg>
				</button>
				<img
					v-if="!backTo"
					:src="logo"
					alt="BuildSuite"
					width="28"
					height="28"
					class="w-7 h-7 flex-shrink-0"
					data-field-logo
				/>
				<h1 class="text-base font-semibold text-ink-900 truncate flex-1">{{ title }}</h1>
				<button
					type="button"
					class="w-11 h-11 flex items-center justify-center"
					:aria-label="__('Menu')"
					data-field-menu
					@click="menuOpen = !menuOpen"
				>
					<img
						v-if="avatarUrl"
						:src="avatarUrl"
						:alt="me?.full_name || ''"
						class="w-8 h-8 rounded-full object-cover"
					/>
					<span
						v-else
						class="w-8 h-8 rounded-full bg-brand-100 text-brand-700 text-xs font-semibold flex items-center justify-center"
						>{{ initials }}</span
					>
				</button>
			</header>

			<!-- avatar menu -->
			<div v-if="menuOpen" class="fixed inset-0 z-50" @click="menuOpen = false">
				<div class="absolute inset-0 bg-ink-900/30"></div>
				<div
					class="absolute right-0 left-0 field-col px-3"
					style="top: calc(3.5rem + env(safe-area-inset-top, 0px))"
					@click.stop
				>
					<div
						class="bg-white border border-ink-200 rounded-2xl shadow-lg overflow-hidden"
						data-field-menu-panel
					>
						<div class="px-4 py-3 border-b border-ink-100">
							<div class="text-base font-semibold text-ink-900">
								{{ me?.full_name }}
							</div>
							<div v-if="me?.persona" class="text-sm text-ink-500">
								{{ __(me.persona) }}
							</div>
						</div>
						<button
							type="button"
							class="w-full text-left px-4 py-3 min-h-[48px] text-base text-ink-700 active:bg-ink-50"
							data-field-full-app
							@click="openFullApp"
						>
							{{ __("Open full app") }} →
						</button>
						<div class="border-t border-ink-100">
							<button
								type="button"
								class="w-full text-left px-4 py-3 min-h-[48px] text-base text-ink-700 active:bg-ink-50"
								data-field-logout
								@click="logout(FIELD_ROUTE)"
							>
								{{ __("Log out") }}
							</button>
						</div>
					</div>
				</div>
			</div>

			<!-- page body -->
			<main>
				<router-view />
			</main>

			<!-- confirmations (showToast), above the bottom bar -->
			<div
				v-if="toasts.length"
				class="fixed inset-x-0 z-50 flex flex-col items-center gap-2 px-4 pointer-events-none"
				style="bottom: calc(6.5rem + env(safe-area-inset-bottom, 0px))"
				data-field-toast
			>
				<div
					v-for="t in toasts"
					:key="t.id"
					class="text-sm px-4 py-2.5 rounded-full shadow-lg"
					:class="
						t.type === 'error' ? 'bg-danger-700 text-white' : 'bg-ink-900 text-white'
					"
				>
					{{ t.message }}
				</div>
			</div>
		</div>
	</div>
</template>

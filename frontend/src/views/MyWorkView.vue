<script setup>
// My Work: the home (/home) for every role (prototype V3, S479-S481). One headline, one line under
// it, and the person's work in three horizons: Today (what needs them now, what to keep an eye
// on), This week and This month (what falls due, and the month's loose ends). Their to-dos have a
// panel beside it, following the tab. At most three rows per list until asked for more.
//
// Everything comes from api.my_work.get_my_work, read as the person, so a role sees only the
// records it may read; a row's button opens the place where that work is done. Review items open
// in Review. Installed apps add their own widgets through four slots (SDK 1.12), each given
// { horizon, persona, homeKind } (the tab, the persona's slug and its home kind):
//   my-work.top             above the horizon tabs
//   my-work.headline.after  under the headline (e.g. an assistant's ask box)
//   my-work.lists.after     after the lists
//   my-work.side            under the to-dos
import { computed, onMounted, ref, watch } from "vue";
import { getMyWork } from "@/data/myWorkApi";
import { useSessionStore } from "@/stores/session";
import { useUserNames } from "@/composables/useUserNames";
import { useActiveCompany } from "@/composables/useActiveCompany";
import { __, currentLang } from "@/utils/translate";
import { isoDate } from "@/utils/parseWhen";
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import MyWorkList from "@/components/mywork/MyWorkList.vue";
import TodoPanel from "@/components/mywork/TodoPanel.vue";
import WorkspaceIcon from "@/components/WorkspaceIcon.vue";
import { LATN_DATE } from "@/utils/format";

const session = useSessionStore();
const { userName } = useUserNames();
const activeCompany = useActiveCompany();
const me = computed(() => (session.user && session.user !== "Guest" ? session.user : ""));
const firstName = computed(() => String(userName(me.value) || "").split(" ")[0] || "");

const HORIZONS = [
	{ key: "today", label: "Today" },
	{ key: "week", label: "This week" },
	{ key: "month", label: "This month" },
];
const tab = ref("today");

// ---- data: one tab at a time, the others' counts come with it ---------------------------------
const pages = ref({}); // horizon -> payload
const loading = ref(true);
const error = ref("");
async function load(horizon = tab.value) {
	loading.value = !pages.value[horizon];
	try {
		pages.value = { ...pages.value, [horizon]: await getMyWork(horizon) };
		error.value = "";
	} catch (e) {
		error.value = e.message;
	} finally {
		loading.value = false;
	}
}
onMounted(() => load());
watch(tab, (h) => load(h));
watch(activeCompany, () => {
	pages.value = {};
	load();
});
const page = computed(() => pages.value[tab.value] || null);
// What every My Work slot gets. The persona comes with the first page read.
const slotContext = computed(() => {
	const first = Object.values(pages.value).find(Boolean);
	return {
		horizon: tab.value,
		persona: first?.role || null,
		homeKind: first?.home_kind || null,
	};
});
const serverCounts = computed(
	() => Object.values(pages.value).find((p) => p?.counts)?.counts || {}
);
const todoCounts = ref({ today: 0, week: 0, month: 0 });

// ---- cleared rows: hidden for the rest of the day, per person, in this browser ----------------
const today = isoDate(new Date()); // local day, not UTC
const clearedKey = computed(() => `bs-my-work-cleared:${me.value}`);
function readCleared() {
	try {
		const raw = JSON.parse(localStorage.getItem(clearedKey.value) || "{}");
		return raw.day === today && Array.isArray(raw.keys) ? raw.keys : [];
	} catch {
		return [];
	}
}
const cleared = ref(readCleared());
function clear(row) {
	cleared.value = [...new Set([...cleared.value, row.key])];
	try {
		localStorage.setItem(
			clearedKey.value,
			JSON.stringify({ day: today, keys: cleared.value })
		);
	} catch {
		// private mode: cleared for this visit only
	}
}
const visible = (rows) => (rows || []).filter((r) => !cleared.value.includes(r.key));

const needs = computed(() => visible(page.value?.needs));
const watchRows = computed(() => visible(page.value?.watch));
const ahead = computed(() => page.value?.ahead || []);
const close = computed(() => page.value?.close || []);

const counts = computed(() => ({
	today:
		(tab.value === "today" ? needs.value.length : serverCounts.value.today || 0) +
		todoCounts.value.today,
	week: (serverCounts.value.week || 0) + todoCounts.value.week,
	month: (serverCounts.value.month || 0) + todoCounts.value.month,
}));

// ---- headline ----------------------------------------------------------------------------------
function fmtDay(iso, withWeekday = false) {
	if (!iso) return "";
	return new Date(`${String(iso).slice(0, 10)}T00:00:00`).toLocaleDateString(
		currentLang() || undefined,
		withWeekday
			? { ...LATN_DATE, weekday: "short", day: "numeric", month: "short" }
			: { ...LATN_DATE, day: "numeric", month: "short" }
	);
}
const dateLine = fmtDay(today, true);
const headline = computed(() => {
	if (tab.value === "today" && page.value) {
		const n = needs.value.length;
		if (!n) return __("Nothing needs you right now");
		return n === 1 ? __("1 thing needs you today") : __("{0} things need you today", [n]);
	}
	return page.value?.headline || "";
});
const subline = computed(() => {
	if (tab.value === "today") {
		const h = new Date().getHours();
		const greeting =
			h < 12 ? __("Good morning") : h < 17 ? __("Good afternoon") : __("Good evening");
		return firstName.value ? `${greeting}, ${firstName.value}.` : `${greeting}.`;
	}
	const w = page.value?.windows?.[tab.value];
	return w ? __("{0} to {1}", [fmtDay(w[0]), fmtDay(w[1])]) : "";
});

// ---- first visit: the three places a person needs, once ---------------------------------------
const welcomeKey = computed(() => `bs-my-work-welcome:${me.value}`);
function welcomeSeen() {
	try {
		return localStorage.getItem(welcomeKey.value) === "1";
	} catch {
		return true;
	}
}
const showWelcome = ref(welcomeSeen() === false);
function finishWelcome() {
	showWelcome.value = false;
	try {
		localStorage.setItem(welcomeKey.value, "1");
	} catch {
		// private mode: shown again next visit
	}
}
</script>

<template>
	<div class="min-h-full" data-test="my-work">
		<div class="max-w-5xl mx-auto px-4 sm:px-6 pt-5 pb-24 sm:py-7">
			<div class="text-xs text-ink-500 mb-1">{{ dateLine }}</div>

			<!-- First visit: three places, nothing else. -->
			<section
				v-if="showWelcome"
				class="bg-white border border-brand-200 rounded-lg p-5 mb-6"
				data-test="my-work-welcome"
			>
				<div class="flex items-start gap-3">
					<span
						class="w-9 h-9 rounded-xl bg-brand-600 text-white flex items-center justify-center shrink-0"
					>
						<WorkspaceIcon slug="sun" :size="18" :stroke-width="2" />
					</span>
					<div class="min-w-0 flex-1">
						<h2 class="text-base font-semibold text-ink-900">
							{{
								firstName
									? __("Welcome to BuildSuite, {0}", [firstName])
									: __("Welcome to BuildSuite")
							}}
						</h2>
						<p class="text-sm text-ink-600 mt-0.5">
							{{
								__(
									"Three places are all you need to start. Everything else can wait."
								)
							}}
						</p>
						<ol class="mt-4 grid sm:grid-cols-3 gap-3">
							<li class="rounded-lg bg-ink-50 p-3">
								<div class="text-[11px] font-semibold text-brand-700">
									{{ __("1 · My Work") }}
								</div>
								<div class="text-sm text-ink-800 mt-1">
									{{
										__(
											"This page. Today, this week, this month and your to-dos, for your role."
										)
									}}
								</div>
							</li>
							<li class="rounded-lg bg-ink-50 p-3">
								<div class="text-[11px] font-semibold text-brand-700">
									{{ __("2 · Review") }}
								</div>
								<div class="text-sm text-ink-800 mt-1">
									{{
										__(
											"Decisions waiting on you, checked before you decide, and what you sent for approval."
										)
									}}
								</div>
							</li>
							<li class="rounded-lg bg-ink-50 p-3">
								<div class="text-[11px] font-semibold text-brand-700">
									{{ __("3 · Workspaces") }}
								</div>
								<div class="text-sm text-ink-800 mt-1">
									{{
										__(
											"Every module, folded in the side panel until you need it."
										)
									}}
								</div>
							</li>
						</ol>
						<button
							type="button"
							class="mt-4 px-3 py-1.5 rounded-md bg-brand-700 text-white text-sm font-medium hover:bg-brand-800"
							@click="finishWelcome"
						>
							{{ __("Got it") }}
						</button>
					</div>
				</div>
			</section>

			<ExtensionSlot name="my-work.top" :context="slotContext" wrapper-class="mb-5" />

			<!-- Horizon tabs -->
			<div
				class="flex items-center gap-1 border-b border-ink-200 mb-5"
				role="tablist"
				:aria-label="__('Horizon')"
			>
				<button
					v-for="h in HORIZONS"
					:key="h.key"
					type="button"
					role="tab"
					:aria-selected="tab === h.key"
					class="px-3 py-2 -mb-px text-sm border-b-2 flex items-center gap-1.5"
					:class="
						tab === h.key
							? 'border-brand-700 text-ink-900 font-medium'
							: 'border-transparent text-ink-500 hover:text-ink-800'
					"
					:data-test="`my-work-tab-${h.key}`"
					@click="tab = h.key"
				>
					{{ __(h.label) }}
					<span
						class="text-[11px] tabular-nums px-1.5 rounded-full"
						:class="
							tab === h.key ? 'bg-brand-700 text-white' : 'bg-ink-100 text-ink-600'
						"
						>{{ counts[h.key] }}</span
					>
				</button>
			</div>

			<div class="grid lg:grid-cols-[minmax(0,1fr)_300px] gap-6 lg:gap-8 items-start">
				<div class="min-w-0">
					<h1
						class="text-2xl sm:text-3xl font-semibold text-ink-900 tracking-tight"
						data-test="my-work-headline"
					>
						<template v-if="headline">{{ headline }}</template>
						<span
							v-else
							class="inline-block h-8 w-2/3 rounded bg-ink-100 animate-pulse"
						></span>
					</h1>
					<p class="mt-1.5 text-[15px] text-ink-500">{{ subline }}</p>

					<ExtensionSlot
						name="my-work.headline.after"
						:context="slotContext"
						wrapper-class="mt-5"
					/>

					<div
						v-if="error"
						class="mt-6 rounded-lg px-3 py-2 text-sm bg-danger-50 text-danger-800 border border-danger-100"
					>
						{{ error }}
					</div>

					<template v-if="tab === 'today'">
						<MyWorkList
							:title="__('Needs you')"
							:rows="needs"
							:loading="loading"
							dismissible
							:empty-text="
								__(
									'You are all caught up. New requests and approvals will appear here.'
								)
							"
							@dismiss="clear"
						/>
						<MyWorkList
							v-if="!loading"
							:title="__('Keep an eye on')"
							:rows="watchRows"
							collapsible
							dismissible
							@dismiss="clear"
						/>
					</template>
					<template v-else>
						<MyWorkList
							v-if="tab === 'month' && !loading"
							:title="__('Close out the month')"
							:rows="close"
						/>
						<MyWorkList
							:title="__('Coming up')"
							:rows="ahead"
							:loading="loading"
							dated
							:empty-text="
								tab === 'week'
									? __('Nothing of yours falls due in the next seven days.')
									: __(
											'Nothing of yours falls due after this week, in the next thirty days.'
									  )
							"
						/>
					</template>

					<ExtensionSlot
						name="my-work.lists.after"
						:context="slotContext"
						wrapper-class="mt-8"
					/>
				</div>

				<div class="min-w-0 lg:sticky lg:top-4">
					<TodoPanel :horizon="tab" @counts="todoCounts = $event" />
					<ExtensionSlot
						name="my-work.side"
						:context="slotContext"
						wrapper-class="mt-6"
					/>
				</div>
			</div>
		</div>
	</div>
</template>

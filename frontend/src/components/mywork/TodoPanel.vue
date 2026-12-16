<script setup>
// My Work's to-dos panel (prototype V3, S480): the to-dos on my own list that are not done,
// following the tab: Today shows what is overdue, due today or undated; This week the next seven
// days; This month days 8 to 30. The box takes a date in words ("call the supplier Friday").
// Ticking one closes it. The full board stays at /todo.
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { listMyOpenTodos, saveTodo, setTodoStatus } from "@/data/todoApi";
import { useDataStore } from "@/stores";
import { __, currentLang } from "@/utils/translate";
import { isoDate, parseWhen } from "@/utils/parseWhen";
import WorkspaceIcon from "@/components/WorkspaceIcon.vue";
import { LATN_DATE } from "@/utils/format";

const props = defineProps({
	horizon: { type: String, default: "today" }, // today | week | month
	limit: { type: Number, default: 3 },
});
const emit = defineEmits(["counts"]);

const store = useDataStore();
const todos = ref([]);
const total = ref(0);
const loading = ref(true);
const error = ref("");

const today = () => isoDate(new Date());
function offset(days) {
	const d = new Date();
	d.setDate(d.getDate() + days);
	return isoDate(d);
}
// today | week | month | later, from a to-do's date (undated ones belong to today).
function bucket(t) {
	if (!t.date || t.date <= today()) return "today";
	if (t.date <= offset(7)) return "week";
	if (t.date <= offset(30)) return "month";
	return "later";
}
const buckets = computed(() => {
	const out = { today: [], week: [], month: [], later: [] };
	for (const t of todos.value) out[bucket(t)].push(t);
	return out;
});
watch(
	buckets,
	(b) => emit("counts", { today: b.today.length, week: b.week.length, month: b.month.length }),
	{ immediate: true }
);

const list = computed(() => buckets.value[props.horizon] || []);
const title = computed(
	() =>
		({ today: __("Due today"), week: __("Due this week"), month: __("Due this month") }[
			props.horizon
		])
);
const emptyText = computed(
	() =>
		({
			today: __("Nothing due today."),
			week: __("Nothing due this week."),
			month: __("Nothing due this month."),
		}[props.horizon])
);
const expanded = ref(false);
watch(
	() => props.horizon,
	() => (expanded.value = false)
);
const shown = computed(() => (expanded.value ? list.value : list.value.slice(0, props.limit)));

async function load() {
	try {
		const res = await listMyOpenTodos(100);
		todos.value = res?.todos || [];
		total.value = res?.total || 0;
		error.value = "";
	} catch (e) {
		error.value = e.message;
	} finally {
		loading.value = false;
	}
}
onMounted(load);

// ---- add -------------------------------------------------------------------------------------
const draft = ref("");
const note = ref("");
const saving = ref(false);
const HORIZON_LABEL = { today: "Today", week: "This week", month: "This month" };
function fmtDate(iso) {
	return new Date(`${iso}T00:00:00`).toLocaleDateString(currentLang() || undefined, {
		...LATN_DATE,
		day: "numeric",
		month: "short",
	});
}
async function add() {
	const raw = draft.value.trim();
	if (!raw || saving.value) return;
	const { date, rest } = parseWhen(raw);
	const description = (rest || raw).replace(/^./, (c) => c.toUpperCase());
	saving.value = true;
	try {
		await saveTodo({ description, date: date || undefined });
		draft.value = "";
		await load();
		store.loadTodoCount();
		const where = bucket({ date });
		note.value =
			where === props.horizon
				? ""
				: where === "later"
				? __("Added, due {0}.", [fmtDate(date)])
				: __("Added, due {0}. It is under {1}.", [
						fmtDate(date),
						__(HORIZON_LABEL[where]),
				  ]);
	} catch (e) {
		note.value = e.message || __("Could not add that.");
	} finally {
		saving.value = false;
	}
}

// ---- close -----------------------------------------------------------------------------------
async function close(t) {
	todos.value = todos.value.filter((x) => x.name !== t.name);
	total.value = Math.max(0, total.value - 1);
	try {
		await setTodoStatus(t.name, "Closed");
		store.loadTodoCount();
	} catch (e) {
		error.value = e.message;
		load();
	}
}

function due(t) {
	if (!t.date) return __("No date");
	if (t.date === today()) return __("Today");
	return t.date < today() ? __("Was due {0}", [fmtDate(t.date)]) : fmtDate(t.date);
}
const overdue = (t) => t.date && t.date < today();
</script>

<template>
	<aside class="lg:sticky lg:top-4" data-test="my-work-todos">
		<div class="bg-white border border-ink-200 rounded-lg overflow-hidden">
			<div class="px-4 pt-3.5 pb-2 flex items-center gap-2">
				<WorkspaceIcon slug="check-circle" :size="15" class="text-brand-700" />
				<h2 class="text-sm font-semibold text-ink-900">{{ __("To-dos") }}</h2>
				<span class="text-xs text-ink-500">{{ title }} · {{ list.length }}</span>
			</div>
			<form class="px-4 pb-3" @submit.prevent="add">
				<input
					v-model="draft"
					type="text"
					class="w-full border border-ink-200 rounded-md px-2.5 py-1.5 text-sm bg-white placeholder:text-ink-400 focus:outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
					:placeholder="__('Add a to-do, e.g. call the supplier Friday')"
					:aria-label="__('Add a to-do')"
					:disabled="saving"
					data-test="my-work-todo-input"
				/>
				<div
					v-if="note"
					class="mt-1 text-[11px] text-success-700"
					data-test="my-work-todo-note"
				>
					{{ note }}
				</div>
			</form>
			<div
				v-if="loading"
				class="border-t border-ink-100 px-4 py-3 space-y-2"
				aria-busy="true"
			>
				<div class="h-3 w-3/4 rounded bg-ink-100 animate-pulse"></div>
				<div class="h-3 w-1/2 rounded bg-ink-100 animate-pulse"></div>
			</div>
			<div v-else-if="list.length" class="border-t border-ink-100 divide-y divide-ink-100">
				<label
					v-for="t in shown"
					:key="t.name"
					class="flex items-start gap-2.5 px-4 py-2.5 cursor-pointer hover:bg-ink-50"
					data-test="my-work-todo"
				>
					<input
						type="checkbox"
						class="mt-0.5 w-4 h-4 accent-brand-600 shrink-0"
						:aria-label="__('Mark {0} done', [t.description])"
						@change="close(t)"
					/>
					<span class="min-w-0">
						<span class="block text-sm text-ink-900 leading-snug break-words">{{
							t.description
						}}</span>
						<span
							class="block text-[11px] mt-0.5"
							:class="overdue(t) ? 'text-danger-700' : 'text-ink-500'"
						>
							{{ due(t) }}
							<template v-if="t.assigned_by && t.assigned_by !== t.allocated_to">
								· {{ __("from {0}", [t.assigned_by_name]) }}</template
							>
							<template v-if="t.reference_label">
								· {{ t.reference_label }}</template
							>
						</span>
					</span>
				</label>
				<button
					v-if="list.length > limit"
					type="button"
					class="w-full px-4 py-2 text-xs font-medium text-ink-600 hover:bg-ink-50 text-start"
					@click="expanded = !expanded"
				>
					{{ expanded ? __("Show fewer") : __("Show {0} more", [list.length - limit]) }}
				</button>
			</div>
			<div v-else class="border-t border-ink-100 px-4 py-3 text-xs text-ink-500">
				{{ emptyText }}
			</div>
			<div
				v-if="error"
				class="border-t border-ink-100 px-4 py-2 text-[11px] text-danger-700"
			>
				{{ error }}
			</div>
			<div
				class="border-t border-ink-100 px-4 py-2.5 flex items-center gap-2 text-[11px] text-ink-500"
			>
				<span
					>{{ __("{0} open in all", [total]) }}
					<template v-if="buckets.later.length">
						· {{ __("{0} later", [buckets.later.length]) }}</template
					></span
				>
				<RouterLink
					to="/todo"
					class="ms-auto text-brand-700 hover:underline font-medium"
					>{{ __("Open the board") }}</RouterLink
				>
			</div>
		</div>
	</aside>
</template>

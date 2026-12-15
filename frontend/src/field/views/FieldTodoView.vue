<script setup>
// To-do: my open to-dos (Frappe ToDo allocated to me, Open or In Progress), the same set as the
// full app's My Work to-dos panel (api.field_todo). Overdue first, then by due date. Reached from
// the home's To-do card. A page at a time with Load more, searched on the server.
//
// Done closes a to-do through the full app's endpoint (api.todo.set_todo_status), which checks
// the person may change it. A to-do about a record the Field app has a screen for (a material
// request, an expense, a task...) opens that screen; any other just shows here.
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import FieldLoadMore from "../components/FieldLoadMore.vue";
import { usePagedList } from "../usePagedList";
import { listFieldTodos } from "@/data/fieldTodoApi";
import { setTodoStatus } from "@/data/todoApi";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const router = useRouter();
const list = usePagedList((args) => listFieldTodos(args));
const { rows, total, hasMore, loading, loadingMore, error, search } = list;
onMounted(list.load);
watch(error, (msg) => msg && showToast(msg, "error"));

function due(t) {
	if (t.overdue) return __("Overdue since {0}", [fmtDate(t.date)]);
	if (t.due_today) return __("Due today");
	return t.date ? __("Due {0}", [fmtDate(t.date)]) : __("No due date");
}
function about(t) {
	if (!t.reference_type || !t.reference_name) return "";
	const label = t.reference_label || t.reference_name;
	return label === t.reference_name
		? `${__(t.reference_type)} ${t.reference_name}`
		: `${__(t.reference_type)} ${t.reference_name} · ${label}`;
}
const items = computed(() =>
	rows.value.map((t) => ({
		t,
		subs: [
			about(t),
			[due(t), t.assigned_by_name ? __("from {0}", [t.assigned_by_name]) : ""]
				.filter(Boolean)
				.join(" · "),
		].filter(Boolean),
		pill: t.overdue
			? __("Overdue")
			: t.due_today
			? __("Due today")
			: t.priority === "High"
			? __("High")
			: "",
		pillClass: t.overdue
			? "bg-danger-50 text-danger-700"
			: t.due_today
			? "bg-warning-50 text-warning-700"
			: "bg-ink-100 text-ink-700",
	}))
);

function open(t) {
	if (t.field_route) router.push(t.field_route);
}

const closing = ref("");
async function done(t) {
	if (closing.value) return;
	closing.value = t.name;
	try {
		await setTodoStatus(t.name, "Closed");
		// Off my open list: the next page starts one earlier, as the server now counts it.
		rows.value = rows.value.filter((r) => r.name !== t.name);
		total.value = Math.max(0, total.value - 1);
		showToast(__("Marked done"));
	} catch (err) {
		showToast(err.message, "error");
	} finally {
		closing.value = "";
	}
}
</script>

<template>
	<div class="px-4 pt-4 pb-8" data-field-todos>
		<input
			v-model="search"
			type="search"
			autocomplete="off"
			:placeholder="__('Search to-dos')"
			class="w-full h-12 px-4 mb-3 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
			data-field-list-search
		/>
		<p v-if="loading && !rows.length" class="text-sm text-ink-500 px-1">
			{{ __("Loading…") }}
		</p>
		<div v-else-if="items.length" class="grid gap-2 md:grid-cols-2">
			<div
				v-for="it in items"
				:key="it.t.name"
				class="bg-white border border-ink-200 rounded-2xl flex items-stretch"
				data-field-todo
			>
				<component
					:is="it.t.field_route ? 'button' : 'div'"
					:type="it.t.field_route ? 'button' : undefined"
					class="flex-1 min-w-0 text-start px-4 py-3 rounded-s-2xl"
					:class="it.t.field_route ? 'active:bg-ink-50' : ''"
					@click="open(it.t)"
				>
					<span class="flex items-start gap-2">
						<span
							class="flex-1 min-w-0 text-base font-medium text-ink-900 leading-snug break-words"
							>{{ it.t.description || __("(no description)") }}</span
						>
						<span
							v-if="it.pill"
							class="text-xs px-2.5 py-1 rounded-full whitespace-nowrap flex-shrink-0"
							:class="it.pillClass"
							>{{ it.pill }}</span
						>
					</span>
					<span
						v-for="(s, i) in it.subs"
						:key="i"
						class="block text-sm text-ink-500 mt-0.5 break-words"
						>{{ s }}</span
					>
				</component>
				<button
					type="button"
					class="flex-shrink-0 w-20 border-s border-ink-200 rounded-e-2xl text-sm font-medium text-brand-700 active:bg-brand-50 disabled:opacity-40"
					:disabled="!!closing"
					:aria-label="__('Mark {0} done', [it.t.description || it.t.name])"
					data-field-todo-done
					@click="done(it.t)"
				>
					{{ closing === it.t.name ? __("Working…") : __("Done") }}
				</button>
			</div>
		</div>
		<p v-else-if="search.trim()" class="text-sm text-ink-500 px-1">
			{{ __("Nothing matches “{0}”.", [search.trim()]) }}
		</p>
		<div v-else class="bg-ink-50 rounded-2xl px-4 py-10 text-center">
			<p class="text-base font-medium text-ink-900">
				{{ __("Nothing on your to-do list") }}
			</p>
			<p class="mt-1 text-sm text-ink-600">
				{{ __("To-dos assigned to you, in the field or the office, appear here.") }}
			</p>
		</div>

		<FieldLoadMore
			v-if="rows.length"
			:shown="rows.length"
			:total="total"
			:has-more="hasMore"
			:loading="loadingMore"
			@more="list.loadMore"
		/>
	</div>
</template>

<script setup>
// The Field app's task list (prototype SiteTaskList, S493/S494), for a project's My tasks and for
// My tasks today.
//   - Search is the parent's (v-model:search), sent to the server, so it finds a task anywhere in
//     the list, not only among the loaded ones; the server matches the task, its work package and
//     its project. The list is paged (total / has-more / @more); the server orders it by work
//     package, so a package's tasks arrive together.
//   - With any task in a work package, the list is grouped: one heading per package (name and
//     count, folded until tapped), in package order, and "No work package" last. With none, a
//     plain list. A search opens every group it matches in.
// items: [{ task: { name, subject, project, project_name, work_package, work_package_name,
//                   work_package_order }, subs: [..], pill, pillClass }]
import { computed, ref } from "vue";
import { useRouter } from "vue-router";
import FieldLoadMore from "./FieldLoadMore.vue";
import FieldWorkCard from "./FieldWorkCard.vue";
import { __ } from "@/utils/translate";

const props = defineProps({
	items: { type: Array, default: () => [] },
	emptyTitle: { type: String, default: "" },
	emptyText: { type: String, default: "" },
	search: { type: String, default: "" },
	loading: { type: Boolean, default: false },
	total: { type: Number, default: 0 },
	hasMore: { type: Boolean, default: false },
	loadingMore: { type: Boolean, default: false },
});
defineEmits(["update:search", "more"]);
const router = useRouter();

const searching = computed(() => Boolean(props.search.trim()));
const shown = computed(() => props.items);
const grouped = computed(() => props.items.some((i) => i.task.work_package));
const groups = computed(() => {
	const map = new Map();
	for (const it of shown.value) {
		const key = it.task.work_package || "";
		if (!map.has(key)) {
			map.set(key, {
				key,
				name: key ? it.task.work_package_name || key : __("No work package"),
				sub: key ? it.task.project_name || "" : "",
				order: key ? it.task.work_package_order ?? 0 : Infinity,
				items: [],
			});
		}
		map.get(key).items.push(it);
	}
	return [...map.values()].sort(
		(a, b) =>
			(a.key === "") - (b.key === "") || a.order - b.order || a.name.localeCompare(b.name)
	);
});
// Name the project under a package only when the list spans more than one.
const manyProjects = computed(() => new Set(props.items.map((i) => i.task.project)).size > 1);

const opened = ref(new Set());
function toggle(k) {
	const s = new Set(opened.value);
	s.has(k) ? s.delete(k) : s.add(k);
	opened.value = s;
}
const isOpen = (k) => searching.value || opened.value.has(k);
const open = (it) =>
	router.push(
		`/p/${encodeURIComponent(it.task.project)}/tasks/${encodeURIComponent(it.task.name)}`
	);
</script>

<template>
	<div>
		<input
			v-if="items.length || searching"
			:value="search"
			type="search"
			autocomplete="off"
			:placeholder="__('Search tasks or work packages')"
			class="w-full h-12 px-4 mb-3 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
			data-field-task-search
			@input="$emit('update:search', $event.target.value)"
		/>

		<p v-if="loading && !items.length" class="text-sm text-ink-500 px-1">
			{{ __("Loading…") }}
		</p>
		<p v-else-if="!items.length && searching" class="text-sm text-ink-500 px-1">
			{{ __("No task matches “{0}”.", [search.trim()]) }}
		</p>
		<div v-else-if="!items.length" class="bg-ink-50 rounded-2xl px-4 py-10 text-center">
			<p class="text-base font-medium text-ink-900">{{ emptyTitle || __("No tasks") }}</p>
			<p v-if="emptyText" class="mt-1 text-sm text-ink-600">{{ emptyText }}</p>
		</div>

		<div v-else-if="grouped" class="space-y-4">
			<section v-for="g in groups" :key="g.key" data-field-wp-group>
				<button
					type="button"
					class="w-full flex items-center gap-2 px-1 min-h-[44px] text-start"
					:aria-expanded="isOpen(g.key)"
					@click="toggle(g.key)"
				>
					<svg
						width="16"
						height="16"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="2.5"
						class="text-ink-400 flex-shrink-0 transition-transform rtl:-scale-x-100"
						:class="isOpen(g.key) ? 'rotate-90 rtl:-rotate-90' : ''"
						aria-hidden="true"
					>
						<path d="m9 18 6-6-6-6" />
					</svg>
					<span class="flex-1 min-w-0">
						<span class="block text-sm font-semibold text-ink-800 truncate">{{
							g.name
						}}</span>
						<span
							v-if="manyProjects && g.sub"
							class="block text-xs text-ink-500 truncate"
							>{{ g.sub }}</span
						>
					</span>
					<span
						class="text-xs px-2 py-0.5 rounded-full bg-ink-100 text-ink-700 flex-shrink-0"
						>{{ g.items.length }}</span
					>
				</button>
				<div v-if="isOpen(g.key)" class="grid gap-2 md:grid-cols-2 mt-1">
					<FieldWorkCard
						v-for="it in g.items"
						:key="it.task.name"
						:headline="it.task.subject"
						:subs="it.subs"
						:pill="it.pill"
						:pill-class="it.pillClass"
						@click="open(it)"
					/>
				</div>
			</section>
		</div>

		<div v-else class="grid gap-2 md:grid-cols-2">
			<FieldWorkCard
				v-for="it in shown"
				:key="it.task.name"
				:headline="it.task.subject"
				:subs="it.subs"
				:pill="it.pill"
				:pill-class="it.pillClass"
				@click="open(it)"
			/>
		</div>
		<FieldLoadMore
			v-if="items.length"
			:shown="items.length"
			:total="total"
			:has-more="hasMore"
			:loading="loadingMore"
			@more="$emit('more')"
		/>
	</div>
</template>

<script setup>
// My projects (prototype SiteProjectsView, S231/S493): the active projects the person can see, as
// on the web. A page at a time with Load more; the search (name, ID or client) runs on the server,
// so it finds a project anywhere in the list. With exactly one project, the list steps aside and
// opens it.
import { onMounted } from "vue";
import { useRouter } from "vue-router";
import FieldLoadMore from "../components/FieldLoadMore.vue";
import FieldWorkCard from "../components/FieldWorkCard.vue";
import { usePagedList } from "../usePagedList";
import { rememberProject } from "../useProjectName";
import { getFieldProjects } from "@/data/fieldApi";

const router = useRouter();
const list = usePagedList(async (args) => {
	const page = await getFieldProjects(args);
	(page?.rows || []).forEach((p) => rememberProject(p.name, p.project_name));
	return page;
});
const { rows, total, hasMore, loading, loadingMore, loaded, error, search } = list;

onMounted(async () => {
	await list.load();
	if (!search.value.trim() && total.value === 1 && rows.value.length === 1)
		router.replace(`/p/${encodeURIComponent(rows.value[0].name)}`);
});
</script>

<template>
	<div class="px-4 py-5">
		<p v-if="error" class="text-sm text-danger-700 mb-3">{{ error }}</p>
		<input
			v-if="total || search.trim()"
			v-model="search"
			type="search"
			autocomplete="off"
			:placeholder="__('Search projects')"
			class="w-full h-12 px-4 mb-3 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
			data-field-project-search
		/>
		<p v-if="!loaded && loading" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
		<p v-else-if="!rows.length && search.trim()" class="text-sm text-ink-500 px-1">
			{{ __("No project matches “{0}”.", [search.trim()]) }}
		</p>
		<template v-else-if="rows.length">
			<div class="grid gap-2 md:grid-cols-2">
				<FieldWorkCard
					v-for="p in rows"
					:key="p.name"
					:headline="p.project_name"
					:subs="[p.signal || p.customer || '']"
					icon="site-execution"
					data-field-project
					@click="router.push(`/p/${encodeURIComponent(p.name)}`)"
				/>
			</div>
			<FieldLoadMore
				:shown="rows.length"
				:total="total"
				:has-more="hasMore"
				:loading="loadingMore"
				@more="list.loadMore"
			/>
		</template>
		<div v-else-if="loaded" class="bg-ink-50 rounded-2xl px-4 py-10 text-center">
			<p class="text-base font-medium text-ink-900">
				{{ __("No projects assigned yet") }}
			</p>
			<p class="mt-2 text-sm text-ink-600 leading-relaxed">
				{{
					__(
						"When the office assigns you to a project it appears here. Petty cash and expenses still work from the home screen."
					)
				}}
			</p>
		</div>
	</div>
</template>

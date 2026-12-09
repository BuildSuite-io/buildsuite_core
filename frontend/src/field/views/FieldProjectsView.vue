<script setup>
// My projects (prototype SiteProjectsView, S231/S493): the active projects the person is assigned
// to, with search (name or client). With exactly one, the list steps aside and opens it.
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import FieldWorkCard from "../components/FieldWorkCard.vue";
import { rememberProject } from "../useProjectName";
import { getFieldProjects } from "@/data/fieldApi";

const router = useRouter();
const projects = ref(null);
const error = ref("");

onMounted(async () => {
	try {
		projects.value = await getFieldProjects();
	} catch (err) {
		error.value = err.message;
		projects.value = [];
		return;
	}
	projects.value.forEach((p) => rememberProject(p.name, p.project_name));
	if (projects.value.length === 1)
		router.replace(`/p/${encodeURIComponent(projects.value[0].name)}`);
});

const search = ref("");
const shown = computed(() => {
	const t = search.value.trim().toLowerCase();
	const list = projects.value || [];
	if (!t) return list;
	return list.filter((p) =>
		[p.project_name, p.name, p.customer].filter(Boolean).join(" ").toLowerCase().includes(t)
	);
});
</script>

<template>
	<div class="px-4 py-5">
		<p v-if="projects === null" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
		<p v-else-if="error" class="text-sm text-danger-700">{{ error }}</p>
		<template v-else>
			<input
				v-if="projects.length"
				v-model="search"
				type="search"
				autocomplete="off"
				:placeholder="__('Search projects')"
				class="w-full h-12 px-4 mb-3 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
				data-field-project-search
			/>
			<p v-if="projects.length && !shown.length" class="text-sm text-ink-500 px-1">
				{{ __("No project matches “{0}”.", [search.trim()]) }}
			</p>
			<div v-if="shown.length" class="grid gap-2 md:grid-cols-2">
				<FieldWorkCard
					v-for="p in shown"
					:key="p.name"
					:headline="p.project_name"
					:subs="[p.signal || p.customer || '']"
					icon="site-execution"
					data-field-project
					@click="router.push(`/p/${encodeURIComponent(p.name)}`)"
				/>
			</div>
			<div v-else-if="!projects.length" class="bg-ink-50 rounded-2xl px-4 py-10 text-center">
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
		</template>
	</div>
</template>

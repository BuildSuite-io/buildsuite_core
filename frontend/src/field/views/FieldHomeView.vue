<script setup>
// BuildSuite Field home (prototype SiteHomeView, S493/S497): a greeting, then
//   To review       ONE card with how many decisions wait on the person, by kind. Hidden when
//                   there are none, which for a foreman, site engineer or store keeper is usual.
//   To-do           ONE card too: my open Frappe to-dos (api.field_todo), overdue / due today /
//                   open, the same set as the full app's My Work to-dos.
//   Projects        My projects: how many are active, and a signal for the first one. With one
//                   project it opens that project.
//   Money           Petty cash (the balance) and Expenses (drafts awaiting verification), for
//                   someone who may read them: money follows the person, not the site.
// On a tablet the two cards sit side by side, then Projects beside Money.
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import FieldWorkCard from "../components/FieldWorkCard.vue";
import { useFieldHome } from "../useFieldHome";
import { getFieldTodoSummary } from "@/data/fieldTodoApi";
import { useNow, greetingFor } from "@/composables/useNow";
import { __ } from "@/utils/translate";

const router = useRouter();
const { home, loading, error, load: loadHome } = useFieldHome();

// My to-dos: their own call, so the card never holds up the rest of the home.
const todos = ref({ count: 0, overdue: 0, due_today: 0 });
async function loadTodos() {
	try {
		todos.value = await getFieldTodoSummary();
	} catch {
		// The card then reads "Nothing on your to-do list"; the home's own error says the rest.
	}
}
function load() {
	loadHome();
	loadTodos();
}
onMounted(load);

const now = useNow();
const greeting = computed(() => __(greetingFor(now.value)));

const review = computed(() => home.value?.review || { count: 0, kinds: [] });
const reviewSummary = computed(() => review.value.kinds.map((k) => k.label).join(" · "));

const todoSummary = computed(() => {
	const t = todos.value;
	if (!t.count) return __("Nothing on your to-do list");
	const parts = [];
	if (t.overdue) parts.push(__("{0} overdue", [t.overdue]));
	if (t.due_today) parts.push(__("{0} due today", [t.due_today]));
	parts.push(__("{0} open", [t.count]));
	return parts.join(" · ");
});

const projects = computed(() => home.value?.projects || { count: 0, only: null, signal: "" });
const projectsSummary = computed(() => {
	const p = projects.value;
	if (!p.count) return __("No projects assigned");
	const active = __("{0} active", [p.count]);
	return p.signal ? `${active} · ${p.signal}` : active;
});

const money = computed(() => home.value?.money || null);
</script>

<template>
	<div class="px-4 py-5">
		<p class="text-sm text-ink-500">{{ greeting }},</p>
		<h2 class="text-2xl font-semibold text-ink-900 leading-tight" data-field-name>
			{{ home?.me?.first_name || "" }}
		</h2>

		<p v-if="error" class="mt-4 text-sm text-danger-700" data-field-error>
			{{ error }}
			<button type="button" class="underline ml-1" @click="load">
				{{ __("Try again") }}
			</button>
		</p>
		<p v-else-if="loading && !home" class="mt-6 text-sm text-ink-500">{{ __("Loading…") }}</p>

		<template v-if="home">
			<div class="mt-6 grid gap-2 md:grid-cols-2">
				<!-- to review: one card, only when there is something -->
				<section v-if="review.count" class="min-w-0" data-home-review>
					<FieldWorkCard
						:headline="__('To review')"
						:subs="[reviewSummary]"
						icon="clipboard-list"
						:pill="String(review.count)"
						pill-class="bg-danger-100 text-danger-700"
						@click="router.push('/review')"
					/>
				</section>

				<!-- my to-dos: one card, like To review -->
				<section class="min-w-0" data-home-todos>
					<FieldWorkCard
						:headline="__('To-do')"
						:subs="[todoSummary]"
						icon="check-circle"
						:pill="todos.count ? String(todos.count) : ''"
						:pill-class="
							todos.overdue
								? 'bg-danger-100 text-danger-700'
								: 'bg-ink-100 text-ink-700'
						"
						@click="router.push('/todo')"
					/>
				</section>
			</div>

			<div class="md:grid md:grid-cols-2 md:gap-6">
				<section class="mt-6 min-w-0" data-home-projects>
					<p
						class="text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-2 px-1"
					>
						{{ __("Projects") }}
					</p>
					<FieldWorkCard
						:headline="__('My projects')"
						:subs="[projectsSummary]"
						icon="site-execution"
						:pill="String(projects.count)"
						@click="
							router.push(
								projects.only
									? `/p/${encodeURIComponent(projects.only)}`
									: '/projects'
							)
						"
					/>
				</section>

				<!-- money follows the person, not the site -->
				<section v-if="money" class="mt-6 min-w-0" data-home-money>
					<p
						class="text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-2 px-1"
					>
						{{ __("Money") }}
					</p>
					<div class="space-y-2">
						<FieldWorkCard
							v-if="money.petty_cash"
							:headline="__('Petty cash')"
							:subs="[__('Balance {0}', [money.balance])]"
							icon="hand-coins"
							data-home-petty-cash
							@click="router.push('/money/petty-cash')"
						/>
						<FieldWorkCard
							v-if="money.expenses"
							:headline="__('Expenses')"
							:subs="[
								money.draft_expenses
									? __('{0} awaiting verification', [money.draft_expenses])
									: __('Log site spend'),
							]"
							icon="receipt"
							data-home-expenses
							@click="router.push('/money/expenses')"
						/>
					</div>
				</section>
			</div>
		</template>
	</div>
</template>

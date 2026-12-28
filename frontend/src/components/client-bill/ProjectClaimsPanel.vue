<script setup>
// Claims on a project's Billing tab: how much of the work done has been claimed, certified,
// invoiced and received, and the claims behind it. Covers the project and its sub-projects; a claim
// is raised on one project.
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import NewClaimModal from "@/components/client-bill/NewClaimModal.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { getProjectClaims } from "@/data/clientBillApi";
import { fmtDate, fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	projectId: { type: String, required: true },
	// false: claims from before, or a sub-project's; none is raised here.
	billedByClaims: { type: Boolean, default: true },
});
const router = useRouter();

const data = ref(null);
const error = ref("");
const creating = ref(false);
watch(
	() => props.projectId,
	async (id) => {
		data.value = null;
		error.value = "";
		try {
			data.value = await getProjectClaims(id);
		} catch (err) {
			error.value = err.message;
		}
	},
	{ immediate: true },
);
const claims = computed(() => data.value?.claims || []);
const severalProjects = computed(() => claims.value.some((c) => c.project !== props.projectId));
const cards = computed(() => {
	const s = data.value?.sums;
	if (!s) return [];
	return [
		{
			label: __("Work done"),
			value: s.done,
			note: __("of {0} at the client's prices", [fmtINR(s.contract)]),
		},
		{
			label: __("Not claimed yet"),
			value: s.unclaimed,
			note: __("done, but not certified or with the client"),
		},
		{ label: __("With the client"), value: s.waiting, note: __("waiting to be certified") },
		{
			label: __("Certified"),
			value: s.certified,
			note: __("{0} of it held as retention", [fmtINR(s.retention)]),
		},
		{
			label: __("Received"),
			value: s.received,
			note: __("of {0} invoiced, tax included", [fmtINR(s.invoiced)]),
		},
	];
});
</script>

<template>
	<section data-test="project-claims">
		<div class="flex flex-wrap items-center justify-between gap-2 mb-2">
			<h3 class="text-sm font-semibold text-ink-900">{{ __("Claims to the client") }}</h3>
			<div
				v-if="billedByClaims && data?.can_create"
				class="flex flex-wrap items-center gap-2"
			>
				<span v-if="data.blocker" class="text-[11px] text-ink-500">{{
					data.blocker
				}}</span>
				<button
					type="button"
					class="desk-save-btn"
					data-test="new-claim"
					:disabled="!!data.blocker"
					@click="creating = true"
				>
					{{ __("+ New {0}", [__(data.label)]) }}
				</button>
			</div>
		</div>
		<p v-if="error" class="text-sm text-ink-600">{{ error }}</p>
		<p v-else-if="!data" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
		<template v-else>
			<div class="grid grid-cols-2 md:grid-cols-5 gap-2 mb-3">
				<div
					v-for="c in cards"
					:key="c.label"
					class="bg-white border border-ink-200 rounded-md px-3 py-2"
				>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ c.label }}
					</div>
					<div class="text-sm font-semibold text-ink-900 tabular-nums">
						{{ fmtINR(c.value) }}
					</div>
					<div class="text-[10px] text-ink-500">{{ c.note }}</div>
				</div>
			</div>
			<div v-if="claims.length" class="border border-ink-200 rounded-lg overflow-x-auto">
				<table class="w-full text-sm" style="min-width: 640px">
					<thead class="bg-ink-50 border-b border-ink-200">
						<tr class="text-[11px] uppercase tracking-wider text-ink-500">
							<th class="px-3 py-2 font-medium text-start">{{ __("Claim") }}</th>
							<th v-if="severalProjects" class="px-3 py-2 font-medium text-start">
								{{ __("Project") }}
							</th>
							<th class="px-3 py-2 font-medium text-start">
								{{ __("Work up to") }}
							</th>
							<th class="px-3 py-2 font-medium text-end">{{ __("Claimed") }}</th>
							<th class="px-3 py-2 font-medium text-end">{{ __("Certified") }}</th>
							<th class="px-3 py-2 font-medium text-start">{{ __("Status") }}</th>
						</tr>
					</thead>
					<tbody>
						<tr
							v-for="c in claims"
							:key="c.name"
							class="border-b border-ink-100 last:border-b-0 hover:bg-brand-50/40 cursor-pointer"
							@click="router.push(`/client-bills/${c.name}`)"
						>
							<td class="px-3 py-2.5">
								<DeskLink
									:to="`/client-bills/${c.name}`"
									class="font-mono text-xs"
									@click.stop
									>{{ c.name }}</DeskLink
								>
							</td>
							<td v-if="severalProjects" class="px-3 py-2.5 text-ink-700">
								{{ c.project_name }}
							</td>
							<td class="px-3 py-2.5 text-ink-700">{{ fmtDate(c.period_to) }}</td>
							<td class="px-3 py-2.5 text-end tabular-nums">
								{{ fmtINR(c.gross) }}
							</td>
							<td class="px-3 py-2.5 text-end tabular-nums">
								{{ c.status === "Certified" ? fmtINR(c.certified_gross) : "—" }}
							</td>
							<td class="px-3 py-2.5">
								<StatusBadge :status="c.state" size="xs" />
							</td>
						</tr>
					</tbody>
				</table>
			</div>
			<div
				v-else
				class="border border-dashed border-ink-200 rounded-lg px-4 py-6 text-center text-sm text-ink-500"
			>
				{{ __("Nothing claimed on this project yet.") }}
			</div>
		</template>
		<NewClaimModal
			v-if="creating"
			:label="data.label"
			:project-id="projectId"
			@close="creating = false"
		/>
	</section>
</template>

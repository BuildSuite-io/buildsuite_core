<script setup>
// Claims to the client: what we ask to be paid for work done to date, and what was certified. In
// Project Finance, because a claim covers all the work on a job, not only the subcontracted part.
import { computed, ref } from "vue";
import { useRouter } from "vue-router";
import NewClaimModal from "@/components/client-bill/NewClaimModal.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DocTypeListView from "@/components/doctype/DocTypeListView.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { usePermissions } from "@/composables/usePermissions";
import { useProjectNames } from "@/composables/useProjectNames";
import { useProjectOptions } from "@/composables/useProjectOptions";
import { getClaimLabel, getClaimStates } from "@/data/clientBillApi";
import { fmtDate, fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const router = useRouter();
const { canCreate } = usePermissions();
const { projectName } = useProjectNames();
const { projectOptions } = useProjectOptions();

const label = ref("Progress Claim");
getClaimLabel()
	.then((v) => (label.value = v))
	.catch(() => {});
const creating = ref(false);

const project = ref("");
const status = ref("");
const from = ref("");
const to = ref("");
const filterValues = computed(() => ({
	project: project.value,
	status: status.value,
	from: from.value,
	to: to.value,
}));
const filterFieldMap = {
	project: "project",
	status: "status",
	from: { field: "period_to", op: ">=" },
	to: { field: "period_to", op: "<=" },
};
// Invoiced and paid are read from the invoice, for the rows on the page.
const states = ref({});
async function loadStates(rows) {
	const names = rows.map((r) => r.name);
	if (!names.length) return;
	try {
		states.value = { ...states.value, ...(await getClaimStates(names)) };
	} catch {
		/* the stored status shows instead */
	}
}

const FIELDS = [
	"name",
	"claim_no",
	"project",
	"customer_name",
	"period_to",
	"gross",
	"certified_gross",
	"net_claimable",
	"certified_net",
	"status",
];
const columns = [
	{ key: "name", label: __("Claim"), align: "left", fields: ["name", "claim_no"] },
	{ key: "project", label: __("Project") },
	{ key: "customer_name", label: __("Client") },
	{ key: "period_to", label: __("Work up to") },
	{ key: "gross", label: __("Claimed"), align: "right" },
	{
		key: "certified_gross",
		label: __("Certified"),
		align: "right",
		fields: ["certified_gross", "status"],
	},
	{
		key: "net_claimable",
		label: __("Payable after retention"),
		align: "right",
		fields: ["net_claimable", "status", "certified_net"],
	},
	{ key: "status", label: __("Status") },
];
const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Project Finance"), to: "/project-finance" },
	{ label: __("Client Claims") },
];
</script>

<template>
	<DeskPage
		:title="__('Client Claims')"
		:subtitle="
			__('What you claim from the client for work done to date, and what they certified.')
		"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<button
				v-if="canCreate('clientBill')"
				type="button"
				class="desk-save-btn"
				data-test="new-claim"
				@click="creating = true"
			>
				{{ __("+ New {0}", [__(label)]) }}
			</button>
		</template>

		<DocTypeListView
			doctype="Client Bill"
			:field-order="FIELDS"
			:columns="columns"
			:search-fields="['name', 'customer_name']"
			:link-search="[{ field: 'project', doctype: 'Project', titleField: 'project_name' }]"
			cache-key="buildsuite-client-bill-list"
			row-key="name"
			initial-order-by="creation desc"
			:search-placeholder="__('Search claim, client, project…')"
			:empty-message="
				__('No client claims yet. Raise one on a project with an approved estimate.')
			"
			:filter-values="filterValues"
			:filter-field-map="filterFieldMap"
			@row-click="(r) => router.push(`/client-bills/${r.name}`)"
			@rows-change="loadStates"
		>
			<template #filter-chips>
				<div class="w-56">
					<DeskSearchableSelect
						v-model="project"
						:options="projectOptions"
						:placeholder="__('All projects')"
						:search-placeholder="__('Search projects…')"
						allow-clear
					/>
				</div>
				<DeskSelect v-model="status" class="!w-36">
					<option value="">{{ __("Any status") }}</option>
					<option value="Draft">{{ __("Draft") }}</option>
					<option value="Submitted">{{ __("Submitted") }}</option>
					<option value="Certified">{{ __("Certified") }}</option>
				</DeskSelect>
				<label class="flex items-center gap-1.5 text-[11px] text-ink-500">
					{{ __("Work up to") }}
					<DeskInput v-model="from" type="date" class="!w-36" />
					{{ __("to") }}
					<DeskInput v-model="to" type="date" class="!w-36" />
				</label>
			</template>
			<template #cell-name="{ row }">
				<DeskLink
					:to="`/client-bills/${row.name}`"
					class="font-mono text-xs"
					@click.stop
					>{{ row.name }}</DeskLink
				>
				<div class="text-[10px] text-ink-500">{{ __("No. {0}", [row.claim_no]) }}</div>
			</template>
			<template #cell-project="{ row }">{{ projectName(row.project) }}</template>
			<template #cell-period_to="{ row }">{{ fmtDate(row.period_to) }}</template>
			<template #cell-gross="{ row }"
				><span class="tabular-nums">{{ fmtINR(row.gross) }}</span></template
			>
			<template #cell-certified_gross="{ row }"
				><span class="tabular-nums">{{
					row.status === "Certified" ? fmtINR(row.certified_gross) : "—"
				}}</span></template
			>
			<template #cell-net_claimable="{ row }"
				><span class="tabular-nums font-medium text-ink-900">{{
					fmtINR(row.status === "Certified" ? row.certified_net : row.net_claimable)
				}}</span></template
			>
			<template #cell-status="{ row }"
				><StatusBadge :status="states[row.name] || row.status" size="xs"
			/></template>
		</DocTypeListView>

		<NewClaimModal v-if="creating" :label="label" @close="creating = false" />
	</DeskPage>
</template>

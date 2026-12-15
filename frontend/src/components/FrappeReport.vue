<script setup>
// Generic, report-agnostic renderer for a Frappe/ERPNext Report (Query or Script).
//
// Filters come from the REPORT itself, resolved the way the Desk does (query_report.js):
// the report's client script is evaluated for its dynamic filters (frappe.query_reports
// [name].filters) incl. their computed defaults, falling back to the Report Filter child
// table when the script defines none. So any report's filters render here — the component
// is agnostic of which workspace links it. Each fieldtype maps to a control (Link /
// Select / Date / Check / number / data); Apply re-runs the report server-side with the
// values, seeded from the report's defaults. A client-side search filters the returned
// rows, then pagination. Themed for light + dark.
import { ref, reactive, computed, watch } from "vue";
import { useRoute, RouterLink } from "vue-router";
import { decorateRecord } from "@/data/search";
import { runReport, getReportFilters } from "@/data/reportApi";
import { evalReportFilters } from "@/utils/reportFilters";
import { useActiveCompany } from "@/composables/useActiveCompany";
import { fmtINR, fmtDate, LATN, numberLocale } from "@/utils/format";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import ReportChart from "@/components/ReportChart.vue";
import { __ } from "@/utils/translate";

const props = defineProps({
	report: { type: String, required: true },
	pageSize: { type: Number, default: 50 },
});

const activeCompany = useActiveCompany();
const route = useRoute();
const loading = ref(true);
const error = ref("");
const columns = ref([]);
const rows = ref([]);
// Extra render payloads from the report's execute(), matching the Desk.
const reportSummary = ref([]); // number cards
const chart = ref(null); // frappe-charts spec

// Filter values supplied via the URL query (a deep-linked report view). These override
// the report's own computed defaults, so a shared link renders exactly what it encodes.
// This also covers reports whose filters we can't evaluate client-side — e.g. ERPNext's
// financial statements, whose script pulls filters from erpnext.financial_statements
// (absent from our shim), so they'd otherwise run with no filters and error.
// Navigation-only params (breadcrumb + subtitle), never report filters.
const ROUTE_KEYS = new Set(["from", "fromLabel", "desc"]);
const urlFilters = computed(() => {
	const out = {};
	for (const [k, v] of Object.entries(route.query || {})) {
		if (ROUTE_KEYS.has(k)) continue;
		out[k] = Array.isArray(v) ? v[v.length - 1] : v;
	}
	return out;
});

// --- filters (report-defined) ---
const filterDefs = ref([]);
const filterValues = reactive({});
const NUMERIC = new Set(["Currency", "Float", "Int", "Percent"]);
// A status column renders as a StatusBadge (one place → every report's status column gets badges:
// WO / MB / Bill registers, Requests-waiting, etc.).
function isStatusCol(col) {
	const f = (col.fieldname || "").toLowerCase();
	return f === "status" || f.endsWith("_status");
}
// A Link-type column whose value is a record → route to that record's detail (bespoke view when
// one exists, else the generic records browser), so reference columns (WO / MB / Bill / Invoice)
// are clickable. Project/party columns are returned as plain names (Data), so they don't link.
function recordRoute(col, row) {
	if (col.fieldtype !== "Link" || !col.options) return null;
	// A total/summary row's cells hold labels ("Total"), not record ids — never link them.
	if (row && typeof row === "object" && row.is_total) return null;
	const v = cellRaw(row, col);
	if (v === null || v === undefined || v === "") return null;
	return decorateRecord({ doctype: col.options, name: v }).to;
}

function seedFilters(defs) {
	for (const k of Object.keys(filterValues)) delete filterValues[k];
	for (const f of defs) {
		filterValues[f.fieldname] =
			f.fieldtype === "Check" ? Number(f.default) || 0 : f.default ?? "";
	}
}
// Link filters should show a readable title, not the record id. Map the common report
// filter doctypes to their title field; unknown doctypes fall back to `name`.
const TITLE_FIELDS = {
	Project: "project_name",
	Customer: "customer_name",
	Supplier: "supplier_name",
	Item: "item_name",
	Employee: "employee_name",
	"Cost Center": "cost_center_name",
	Warehouse: "warehouse_name",
	Task: "subject",
};
function labelFieldFor(doctype) {
	return TITLE_FIELDS[doctype] || "name";
}
function selectOptions(f) {
	return (f.options || "")
		.split("\n")
		.map((o) => o.trim())
		.filter(Boolean);
}
// The applied (non-empty) filters as {label, value}, for the print-only summary — so a printed
// report states which filters produced it. Dates/checks are formatted; Link ids show as-is.
function filterDisplay(f) {
	const v = filterValues[f.fieldname];
	if (v === "" || v === null || v === undefined) return null;
	if (f.fieldtype === "Check") return v ? "Yes" : null;
	if (f.fieldtype === "Date" || f.fieldtype === "Datetime") return fmtDate(v);
	return String(v);
}
const activeFilters = computed(() =>
	filterDefs.value
		.map((f) => ({ label: f.label, value: filterDisplay(f) }))
		.filter((x) => x.value !== null)
);

const missingRequired = computed(() =>
	filterDefs.value.filter(
		(f) =>
			f.mandatory && (filterValues[f.fieldname] === "" || filterValues[f.fieldname] == null)
	)
);

async function runWith() {
	if (missingRequired.value.length) {
		error.value = `Set the required filter${
			missingRequired.value.length > 1 ? "s" : ""
		}: ${missingRequired.value.map((f) => f.label).join(", ")}.`;
		rows.value = [];
		columns.value = [];
		return;
	}
	loading.value = true;
	error.value = "";
	try {
		const res = await runReport(props.report, { ...filterValues });
		columns.value = (res.columns || [])
			.filter((c) => c && (c.label || c.fieldname))
			.map((c, i) => ({
				label: c.label || c.fieldname || `Column ${i + 1}`,
				fieldname: c.fieldname || c.label || String(i),
				fieldtype: c.fieldtype || "Data",
				// The link target doctype — without it recordRoute() can't build a route, so a
				// Link column renders as plain text instead of a clickable link.
				options: c.options || "",
				index: i,
				align: NUMERIC.has(c.fieldtype) ? "right" : "left",
			}));
		rows.value = res.result || [];
		reportSummary.value = res.report_summary || [];
		chart.value = res.chart || null;
		collapsed.value = new Set();
		page.value = 1;
	} catch (err) {
		error.value = err.message || __("Failed to run report.");
		columns.value = [];
		rows.value = [];
		reportSummary.value = [];
		chart.value = null;
	} finally {
		loading.value = false;
	}
}

// --- number cards (report_summary) ---
function summaryValueText(card) {
	const v = card.value;
	switch (card.datatype) {
		case "Currency":
			return fmtINR(v);
		case "Percent":
			return `${Math.round((Number(v) || 0) * 100) / 100}%`;
		case "Int":
			return Number(v).toLocaleString(numberLocale("INR"), LATN);
		case "Float":
			return Number(v).toLocaleString(numberLocale("INR"), {
				...LATN,
				minimumFractionDigits: 2,
				maximumFractionDigits: 2,
			});
		default:
			return v === null || v === undefined || v === "" ? "—" : String(v);
	}
}
function summaryTone(card) {
	const ind = (card.indicator || "").toLowerCase();
	if (ind.includes("red") || ind.includes("danger")) return "text-danger-700";
	if (ind.includes("green") || ind.includes("success")) return "text-success-700";
	if (ind.includes("orange") || ind.includes("yellow") || ind.includes("warn"))
		return "text-warning-700";
	if (ind.includes("blue")) return "text-info-700";
	return "text-ink-900";
}

// Some reports (e.g. ERPNext's financial statements) build their filters from a shared
// JS module we can't evaluate in the shim, so no defs come back — but the deep link
// carries the filter values. Synthesize editable controls from the URL keys so those
// reports still get a filter bar. Types are inferred; a handful of well-known keys map
// to proper Link / Select pickers.
const KNOWN_LINKS = {
	company: "Company",
	cost_center: "Cost Center",
	project: "Project",
	warehouse: "Warehouse",
	customer: "Customer",
	supplier: "Supplier",
	item_code: "Item",
	account: "Account",
	finance_book: "Finance Book",
	from_fiscal_year: "Fiscal Year",
	to_fiscal_year: "Fiscal Year",
	fiscal_year: "Fiscal Year",
};
const KNOWN_SELECTS = {
	filter_based_on: "Fiscal Year\nDate Range",
	periodicity: "Monthly\nQuarterly\nHalf-Yearly\nYearly",
};
function humanize(k) {
	return k.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());
}
function synthFiltersFromParams(params) {
	return Object.entries(params).map(([k, v]) => {
		let fieldtype = "Data";
		let options = "";
		if (v === "0" || v === "1") fieldtype = "Check";
		else if (KNOWN_LINKS[k]) {
			fieldtype = "Link";
			options = KNOWN_LINKS[k];
		} else if (KNOWN_SELECTS[k]) {
			fieldtype = "Select";
			options = KNOWN_SELECTS[k];
		} else if (k.endsWith("_date")) fieldtype = "Date";
		return { fieldname: k, label: humanize(k), fieldtype, options, mandatory: 0, default: v };
	});
}

async function load() {
	loading.value = true;
	error.value = "";
	try {
		// Prefer the report's DYNAMIC (script) filters — read the same way the Desk does —
		// and fall back to its Report Filter child table, mirroring query_report.js.
		const cfg = (await getReportFilters(props.report)) || {};
		const js = evalReportFilters(cfg.script || "", props.report, {
			company: activeCompany.value,
		});
		filterDefs.value = js.length ? js : cfg.filters || [];
	} catch {
		filterDefs.value = [];
	}
	// No evaluable defs but the URL carries filters → build editable controls from them.
	if (!filterDefs.value.length && Object.keys(urlFilters.value).length) {
		filterDefs.value = synthFiltersFromParams(urlFilters.value);
	}
	seedFilters(filterDefs.value);
	// URL query params win — deep-linked report URLs render as shared. Coerce to the
	// control's type so checkboxes/numbers bind cleanly.
	for (const [k, v] of Object.entries(urlFilters.value)) {
		const def = filterDefs.value.find((f) => f.fieldname === k);
		if (def?.fieldtype === "Check") filterValues[k] = v === "1" || v === 1 ? 1 : 0;
		else if (def && NUMERIC.has(def.fieldtype)) filterValues[k] = Number(v);
		else filterValues[k] = v;
	}
	await runWith();
}
watch(() => [props.report, route.fullPath], load, { immediate: true });

function applyFilters() {
	page.value = 1;
	runWith();
}
function clearFilters() {
	seedFilters(filterDefs.value);
	runWith();
}

// --- cells ---
function cellRaw(row, col) {
	if (Array.isArray(row)) return row[col.index];
	return row?.[col.fieldname];
}
function cellText(row, col) {
	const v = cellRaw(row, col);
	if (v === null || v === undefined || v === "") return "—";
	switch (col.fieldtype) {
		case "Currency":
			return fmtINR(v);
		case "Percent":
			return `${Math.round((Number(v) || 0) * 100) / 100}%`;
		case "Int":
			return Number(v).toLocaleString(numberLocale("INR"), LATN);
		case "Float":
			return Number(v).toLocaleString(numberLocale("INR"), {
				...LATN,
				minimumFractionDigits: 2,
				maximumFractionDigits: 2,
			});
		case "Date":
		case "Datetime":
			return fmtDate(v);
		default:
			return String(v);
	}
}

// --- client-side search + pagination ---
const search = ref("");
const filtered = computed(() => {
	const q = search.value.trim().toLowerCase();
	if (!q) return rows.value;
	return rows.value.filter((row) =>
		columns.value.some((col) => {
			const v = cellRaw(row, col);
			return v != null && String(v).toLowerCase().includes(q);
		})
	);
});
const page = ref(1);

// --- tree (hierarchical reports carry `indent` + `is_group` per row) ---
const isTree = computed(() =>
	rows.value.some((r) => r && typeof r === "object" && r.indent != null)
);
const collapsed = ref(new Set());
function rowIndent(r) {
	return Math.max(0, Math.round(Number(r?.indent) || 0));
}
function isGroupRow(r) {
	return !!(r && typeof r === "object" && r.is_group);
}
function toggleCollapse(key) {
	const s = new Set(collapsed.value);
	s.has(key) ? s.delete(key) : s.add(key);
	collapsed.value = s;
}

// Rows to render: the full tree (collapse applied, no pagination) when hierarchical,
// else the current page. Each entry carries display depth + group/collapsed state.
const bodyRows = computed(() => {
	if (isTree.value) {
		const src = filtered.value;
		const searching = !!search.value.trim();
		const out = [];
		let hideBelow = Infinity; // skip rows deeper than a collapsed group
		for (let i = 0; i < src.length; i++) {
			const r = src[i];
			const depth = rowIndent(r);
			if (!searching && depth > hideBelow) continue;
			if (!searching) hideBelow = Infinity;
			const group = isGroupRow(r);
			const isCollapsed = group && collapsed.value.has(i);
			out.push({ row: r, depth, group, key: i, collapsed: isCollapsed });
			if (!searching && isCollapsed) hideBelow = depth;
		}
		return out;
	}
	const start = (page.value - 1) * props.pageSize;
	return filtered.value
		.slice(start, start + props.pageSize)
		.map((row) => ({ row, depth: 0, group: false, key: null, collapsed: false }));
});

const pageCount = computed(() =>
	isTree.value ? 1 : Math.max(1, Math.ceil(filtered.value.length / props.pageSize))
);
watch(search, () => (page.value = 1));
function go(delta) {
	page.value = Math.min(pageCount.value, Math.max(1, page.value + delta));
}

const inputClass =
	"text-xs px-2 py-1.5 border border-ink-200 rounded-md bg-white text-ink-900 focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400";
</script>

<template>
	<div>
		<!-- Applied filters — shown only when printing (the interactive bar below is print-hidden),
		     so the printout states which filters produced it. -->
		<div
			v-if="activeFilters.length"
			class="report-print-only mb-3 text-xs border border-ink-300 rounded px-3 py-2"
		>
			<span class="font-semibold">{{ __("Filters:") }}</span>
			<span v-for="(af, i) in activeFilters" :key="af.label">
				{{ af.label }}: <strong>{{ af.value }}</strong
				><span v-if="i < activeFilters.length - 1"> · </span>
			</span>
		</div>

		<!-- Report filter bar (report-defined filters) — interactive; hidden when printing -->
		<div
			v-if="filterDefs.length"
			class="bg-ink-50 border border-ink-200 rounded-lg px-3 py-2.5 mb-3 flex items-end gap-3 flex-wrap print:hidden"
		>
			<div v-for="f in filterDefs" :key="f.fieldname" class="flex flex-col gap-1 min-w-0">
				<label class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ f.label }}<span v-if="f.mandatory" class="text-danger-600"> *</span>
				</label>

				<!-- Link / Dynamic Link -->
				<div v-if="f.fieldtype === 'Link' || f.fieldtype === 'Dynamic Link'" class="w-52">
					<DeskLinkPicker
						v-model="filterValues[f.fieldname]"
						:doctype="f.options || 'DocType'"
						:label-field="labelFieldFor(f.options)"
						value-field="name"
						:placeholder="`All ${f.label.toLowerCase()}`"
					/>
				</div>

				<!-- Select -->
				<DeskSelect
					v-else-if="f.fieldtype === 'Select'"
					v-model="filterValues[f.fieldname]"
					class="!w-44"
				>
					<option value="">{{ __("All") }}</option>
					<option v-for="o in selectOptions(f)" :key="o" :value="o">{{ o }}</option>
				</DeskSelect>

				<!-- Date / Datetime -->
				<input
					v-else-if="f.fieldtype === 'Date' || f.fieldtype === 'Datetime'"
					v-model="filterValues[f.fieldname]"
					type="date"
					:class="inputClass"
				/>

				<!-- Check -->
				<label
					v-else-if="f.fieldtype === 'Check'"
					class="inline-flex items-center gap-1.5 text-xs text-ink-700 h-[30px]"
				>
					<input
						v-model="filterValues[f.fieldname]"
						type="checkbox"
						:true-value="1"
						:false-value="0"
					/>
					<span>{{ __("Yes") }}</span>
				</label>

				<!-- Int / Float / Currency -->
				<input
					v-else-if="NUMERIC.has(f.fieldtype)"
					v-model.number="filterValues[f.fieldname]"
					type="number"
					:class="[inputClass, 'w-28 text-end tabular-nums']"
				/>

				<!-- Data / fallback -->
				<input
					v-else
					v-model="filterValues[f.fieldname]"
					type="text"
					:class="[inputClass, 'w-44']"
				/>
			</div>

			<div class="flex items-center gap-2 ms-auto">
				<button
					type="button"
					class="text-[11px] text-ink-500 hover:underline"
					@click="clearFilters"
				>
					{{ __("Clear") }}
				</button>
				<button type="button" class="text-xs desk-save-btn" @click="applyFilters">
					{{ __("Apply") }}
				</button>
			</div>
		</div>

		<!-- Number cards (report_summary) -->
		<div
			v-if="!loading && !error && reportSummary.length"
			class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3 mb-3"
		>
			<div
				v-for="(card, i) in reportSummary"
				:key="i"
				class="bg-white border border-ink-200 rounded-lg px-3 py-2.5"
			>
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ card.label }}
				</div>
				<div class="text-lg font-semibold tabular-nums mt-0.5" :class="summaryTone(card)">
					{{ summaryValueText(card) }}
				</div>
			</div>
		</div>

		<!-- Chart -->
		<ReportChart v-if="!loading && !error && chart" :chart="chart" />

		<!-- Search + count -->
		<div class="flex items-center gap-3 mb-3 flex-wrap print:hidden">
			<input
				v-model="search"
				type="text"
				:placeholder="__('Search this report…')"
				class="text-xs px-2.5 py-1.5 border border-ink-200 rounded-md bg-white text-ink-900 focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400 w-64 max-w-full"
			/>
			<span v-if="!loading && !error" class="text-[11px] text-ink-400">
				{{
					filtered.length === 1
						? __("{0} row", [
								filtered.length.toLocaleString(numberLocale("INR"), LATN),
						  ])
						: __("{0} rows", [
								filtered.length.toLocaleString(numberLocale("INR"), LATN),
						  ])
				}}
			</span>
		</div>

		<div v-if="loading" class="py-16 text-center text-sm text-ink-400">
			{{ __("Running report…") }}
		</div>
		<div
			v-else-if="error"
			class="bg-danger-50 border border-danger-200 rounded-lg px-4 py-6 text-sm text-danger-700"
		>
			{{ error }}
		</div>

		<template v-else>
			<div class="bg-white border border-ink-200 rounded-lg overflow-x-auto">
				<table class="w-full text-xs">
					<thead
						class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px] border-b border-ink-200"
					>
						<tr>
							<th
								v-for="col in columns"
								:key="col.fieldname"
								class="px-3 py-2 whitespace-nowrap"
								:class="col.align === 'right' ? 'text-end' : 'text-start'"
							>
								{{ col.label }}
							</th>
						</tr>
					</thead>
					<tbody>
						<tr
							v-for="(item, i) in bodyRows"
							:key="i"
							class="border-b border-ink-100 last:border-0 hover:bg-brand-50/30"
							:class="[
								item.group ? 'bg-ink-50/40' : '',
								item.row && item.row.is_total
									? 'font-semibold bg-ink-50 border-t-2 border-ink-300 hover:bg-ink-50'
									: '',
							]"
						>
							<td
								v-for="(col, ci) in columns"
								:key="col.fieldname"
								class="px-3 py-2 whitespace-nowrap"
								:class="[
									col.align === 'right' ? 'text-end tabular-nums' : 'text-start',
									// Retention reads amber (subcontractor bill); other cells default.
									col.fieldname === 'retention'
										? 'text-warning-700 font-medium'
										: 'text-ink-800',
								]"
							>
								<!-- Tree label column: indent by depth + collapse toggle for groups -->
								<span
									v-if="ci === 0 && isTree"
									class="inline-flex items-center gap-1"
									:style="{ paddingInlineStart: item.depth * 16 + 'px' }"
								>
									<button
										v-if="item.group"
										type="button"
										class="w-3 text-ink-400 hover:text-ink-700 leading-none"
										@click="toggleCollapse(item.key)"
									>
										{{ item.collapsed ? "▸" : "▾" }}
									</button>
									<span v-else class="inline-block w-3"></span>
									<span :class="item.group ? 'font-medium text-ink-900' : ''">{{
										cellText(item.row, col)
									}}</span>
								</span>
								<StatusBadge
									v-else-if="isStatusCol(col) && cellText(item.row, col)"
									:status="cellText(item.row, col)"
								/>
								<RouterLink
									v-else-if="recordRoute(col, item.row)"
									:to="recordRoute(col, item.row)"
									class="desk-link"
									@click.stop
								>
									{{ cellText(item.row, col) }}
								</RouterLink>
								<template v-else>{{ cellText(item.row, col) }}</template>
							</td>
						</tr>
						<tr v-if="!bodyRows.length">
							<td
								:colspan="columns.length || 1"
								class="px-3 py-12 text-center text-xs text-ink-400 italic"
							>
								{{ search ? "No rows match the search." : "No rows." }}
							</td>
						</tr>
					</tbody>
				</table>
			</div>

			<!-- Pagination -->
			<div
				v-if="pageCount > 1"
				class="flex items-center justify-end gap-3 mt-3 text-xs text-ink-500 print:hidden"
			>
				<button
					type="button"
					class="px-2 py-1 border border-ink-200 rounded-md disabled:opacity-40 hover:bg-ink-50"
					:disabled="page <= 1"
					@click="go(-1)"
				>
					<span class="bidi-arrow">←</span> {{ __("Prev") }}
				</button>
				<span>{{ __("Page {0} / {1}", [page, pageCount]) }}</span>
				<button
					type="button"
					class="px-2 py-1 border border-ink-200 rounded-md disabled:opacity-40 hover:bg-ink-50"
					:disabled="page >= pageCount"
					@click="go(1)"
				>
					{{ __("Next") }} <span class="bidi-arrow">→</span>
				</button>
			</div>
		</template>
	</div>
</template>

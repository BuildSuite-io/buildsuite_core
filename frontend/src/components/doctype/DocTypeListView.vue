<script setup>
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { watchDebounced } from "@vueuse/core";
import { frappeRequest } from "frappe-ui-frappe-request";
import { __ } from "@/utils/translate";
import DeskList from "@/components/desk/DeskList.vue";
import DeskFilterChip from "@/components/desk/DeskFilterChip.vue";
import DeskFilterEditor from "@/components/desk/DeskFilterEditor.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { fmtDate, LATN } from "@/utils/format";
import { useDocTypeList } from "@/composables/useDocTypeList";
import { activeCompanyFilter } from "@/composables/useActiveCompany";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { filterableFieldsFromMeta, toServerFilter, chipLabel } from "@/utils/listFilters";
import { listColumns, listFilterPresets } from "@/sdk/registry";

const props = defineProps({
	doctype: { type: String, required: true },
	fieldOrder: { type: Array, required: true },
	columns: { type: Array, default: null },
	searchFields: { type: Array, default: () => ["name"] },
	baseFilters: { type: Array, default: () => [] },
	filterValues: { type: Object, default: () => ({}) },
	filterFieldMap: { type: Object, default: () => ({}) },
	pageLength: { type: Number, default: 100 },
	paginated: { type: Boolean, default: true },
	pageSize: { type: Number, default: 10 },
	pageSizeOptions: { type: Array, default: () => [10, 20, 50, 100] },
	cacheKey: { type: [String, Array], default: null },
	initialOrderBy: { type: String, default: "" },
	rowKey: { type: String, default: "name" },
	searchPlaceholder: { type: String, default: "Search" },
	emptyMessage: { type: String, default: "No records found" },
	compact: { type: Boolean, default: false },
	// Search by the NAME of a linked record. A list shows e.g. a task's ID but people type its
	// subject; each rule — { field, doctype, titleField } — resolves the search text against that
	// doctype's title field and ORs the matching IDs into the search on `field`.
	linkSearch: { type: Array, default: () => [] },
});

const emit = defineEmits([
	"row-click",
	"count-change",
	"rows-change",
	"total-change",
	"search-change",
]);

// Reactive [["company","=",<working company>]] (or []) from the topbar switcher — used to
// auto-scope any list whose doctype has a `company` field (see serverFilters).
const companyScopeFilter = activeCompanyFilter();

const search = ref("");
const meta = ref(null);
const metaError = ref(null);
const metaLoading = ref(false);
// Set when a list fetch fails (denied read, invalid field, backend error) so the view can
// show a message instead of letting the rejection go uncaught.
const listError = ref(null);
// Each list read gets a number; only the newest may change listError (see fetchCurrentPage).
let listRequestSeq = 0;
const currentPage = ref(1);
const currentPageSize = ref(props.pageSize);
const totalCount = ref(null);

const sortField = ref("");
const sortDirection = ref("desc");

async function loadMeta() {
	const mode = import.meta.env.VITE_DATA_MODE || "remote";
	if (mode === "local") {
		meta.value = { fields: [] }; // empty meta for local mode
		return;
	}

	metaLoading.value = true;
	metaError.value = null;
	try {
		const response = await fetch("/api/method/frappe.desk.form.load.getdoctype", {
			method: "POST",
			credentials: "include",
			headers: {
				"Content-Type": "application/json",
				Accept: "application/json",
				"X-Frappe-CSRF-Token": window.csrf_token || "",
			},
			body: JSON.stringify({
				doctype: props.doctype,
				with_parent: 1,
			}),
		});

		if (!response.ok) {
			throw new Error(`Doctype meta fetch failed with status ${response.status}`);
		}

		const payload = await response.json();
		const resolved = payload?.docs ? payload : payload?.message;
		meta.value = resolved?.docs?.[0] || null;
	} catch (error) {
		metaError.value = error;
		meta.value = null;
		console.warn("[buildsuite] Failed to fetch doctype meta", error);
	} finally {
		metaLoading.value = false;
	}
}

const systemFields = [
	{ fieldname: "name", label: "ID", fieldtype: "Data" },
	{ fieldname: "owner", label: "Owner", fieldtype: "Link" },
	{ fieldname: "_assign", label: "Assigned To", fieldtype: "Text" },
	{ fieldname: "modified", label: "Updated", fieldtype: "Datetime" },
	{ fieldname: "creation", label: "Created", fieldtype: "Datetime" },
];

const fieldMetaMap = computed(() => {
	const map = new Map();
	for (const f of systemFields) map.set(f.fieldname, f);
	for (const f of meta.value?.fields || []) {
		if (f?.fieldname) map.set(f.fieldname, f);
	}
	return map;
});

const configuredColumns = computed(() => {
	if (!Array.isArray(props.columns) || !props.columns.length) return null;
	return props.columns.filter((column) => column?.key);
});

// Standard/system fields aren't in a doctype's `fields` meta, so the validity filter below
// would silently drop them — including `docstatus`, which a status column derives its state
// from (drop it and every row reads as Draft). Keep them permitted.
const STANDARD_FIELDS = new Set([
	"name",
	"owner",
	"creation",
	"modified",
	"modified_by",
	"docstatus",
	"idx",
]);

const resolvedFields = computed(() => {
	const candidates = configuredColumns.value
		? configuredColumns.value.flatMap((column) => {
				if (Array.isArray(column.fields) && column.fields.length) return column.fields;
				return [column.key];
		  })
		: props.fieldOrder;

	// Before the doctype's meta has loaded, column keys can't be checked, and a view may have a
	// column that isn't a field (e.g. Material Requests' "Items", built in the browser). Asking for
	// it fails the read ("Unknown column"), so until the meta arrives only the view's own
	// field-order (real fields) is requested.
	const valid = meta.value
		? candidates.filter(
				(fieldname) => fieldMetaMap.value.has(fieldname) || STANDARD_FIELDS.has(fieldname)
		  )
		: configuredColumns.value
		? props.fieldOrder
		: candidates;
	const withName = valid.includes("name") ? valid : ["name", ...valid];
	return Array.from(new Set(withName));
});

function defaultColumnLabel(column) {
	if (column.label != null) return column.label;
	const fallbackField =
		Array.isArray(column.fields) && column.fields.length ? column.fields[0] : column.key;
	const metaField = fieldMetaMap.value.get(fallbackField);
	return metaField?.label || column.key;
}

function defaultColumnAlign(column) {
	if (column.align) return column.align;

	if (column.preset === "progress") return "right";
	if (column.preset === "timeline") return "left";

	const fallbackField =
		Array.isArray(column.fields) && column.fields.length ? column.fields[0] : column.key;
	const fieldtype = fieldMetaMap.value.get(fallbackField)?.fieldtype;
	const numericTypes = ["Currency", "Float", "Int", "Percent"];
	return numericTypes.includes(fieldtype) ? "right" : "left";
}

const resolvedColumns = computed(() => {
	if (configuredColumns.value) {
		return configuredColumns.value.map((column) => ({
			key: column.key,
			label: defaultColumnLabel(column),
			align: defaultColumnAlign(column),
			preset: column.preset || "",
			fields: Array.isArray(column.fields) ? column.fields : [],
			renderer: column.renderer || null,
			rendererProps: column.rendererProps || null,
			statusClassMap: column.statusClassMap || null,
			iconFn: typeof column.iconFn === "function" ? column.iconFn : null,
		}));
	}

	return resolvedFields.value.map((fieldname) => {
		const metaField = fieldMetaMap.value.get(fieldname) || {};
		const numericTypes = ["Currency", "Float", "Int", "Percent"];
		return {
			key: fieldname,
			label: metaField.label || fieldname,
			align: numericTypes.includes(metaField.fieldtype) ? "right" : "left",
		};
	});
});

// --- Dynamic (ad-hoc) filters — Frappe-style field/condition/value builder ---------
// Fields offered in the filter editor: standard metadata + the doctype's own value-bearing
// fields, mirroring Frappe's list filter field list.
const filterableFields = computed(() => filterableFieldsFromMeta(meta.value));

const dynamicFilters = ref([]); // [{ fieldname, label, fieldtype, options, condition, value }]

// Preset filters an installed app offers on this doctype (sdk listFilters): chips that narrow the
// list with one click. Several can be on at once; they combine with everything else (AND).
const extPresets = computed(() => listFilterPresets(props.doctype));
const activePresets = ref([]); // preset keys that are on
function togglePreset(key) {
	activePresets.value = activePresets.value.includes(key)
		? activePresets.value.filter((k) => k !== key)
		: [...activePresets.value, key];
}
function presetFilters() {
	return extPresets.value
		.filter((p) => activePresets.value.includes(p.key))
		.flatMap((p) => {
			try {
				return typeof p.filters === "function" ? p.filters() || [] : p.filters;
			} catch (err) {
				console.warn(`[buildsuite] list filter "${p.label}" failed`, err);
				return [];
			}
		});
}
const filterEditorOpen = ref(false);
const editingFilterIndex = ref(-1);

function openFilterEditor() {
	editingFilterIndex.value = -1;
	filterEditorOpen.value = true;
}
function editFilter(i) {
	editingFilterIndex.value = i;
	filterEditorOpen.value = true;
}
function onFilterApply(filter) {
	if (editingFilterIndex.value >= 0) {
		dynamicFilters.value.splice(editingFilterIndex.value, 1, filter);
	} else {
		dynamicFilters.value.push(filter);
	}
	filterEditorOpen.value = false;
	editingFilterIndex.value = -1;
}
function removeFilter(i) {
	dynamicFilters.value.splice(i, 1);
}
function clearFilters() {
	dynamicFilters.value = [];
}

// Deep-link filters: a dashboard tile can open this list with a filter already applied — the same
// chip-based filters a user can add by hand — seeded once from the initial route query. Two forms:
//   • `?filter.<field>=<value>`  — simple equality (a comma value becomes an "in" filter).
//   • `?filters=<JSON>`          — a Frappe filter array `[[field, op, value], …]` for operators,
//                                   ranges and dates (what a Desk list link carries).
const route = useRoute();
// Frappe operator -> the dynamicFilter `condition` the editor + toServerFilter use.
const _COND = { between: "Between", timespan: "Timespan" };
function _tupleToFilter(field, op, value) {
	const meta = fieldMetaMap.value.get(field) || {};
	return {
		fieldname: field,
		label: meta.label || field,
		fieldtype: meta.fieldtype || "Data",
		options: meta.options || "",
		condition: _COND[op] || op || "=",
		value,
	};
}
(function seedFiltersFromQuery() {
	const seeded = [];
	for (const [key, raw] of Object.entries(route.query || {})) {
		if (!key.startsWith("filter.")) continue;
		const field = key.slice("filter.".length);
		const val = Array.isArray(raw) ? raw[0] : raw;
		if (!field || val == null || val === "") continue;
		const meta = fieldMetaMap.value.get(field) || {};
		const isList = String(val).includes(",");
		seeded.push({
			fieldname: field,
			label: meta.label || field,
			fieldtype: meta.fieldtype || "Data",
			options: meta.options || "",
			condition: isList ? "in" : "=",
			value: isList
				? String(val)
						.split(",")
						.map((s) => s.trim())
						.filter(Boolean)
				: val,
		});
	}
	// Rich filter array (operators / ranges / dates).
	try {
		const rawFilters = route.query.filters;
		if (rawFilters) {
			const arr = JSON.parse(Array.isArray(rawFilters) ? rawFilters[0] : rawFilters);
			if (Array.isArray(arr)) {
				for (const t of arr) {
					if (Array.isArray(t) && t.length >= 3)
						seeded.push(_tupleToFilter(t[0], t[1], t[2]));
				}
			}
		}
	} catch {
		/* malformed filters query — ignore */
	}
	if (seeded.length) dynamicFilters.value = seeded;
})();

// Deep-link chips are seeded before the doctype meta has loaded, so they start out labelled with the
// raw fieldname ("task_status"). Once the meta arrives, give them their proper label + fieldtype.
watch(fieldMetaMap, (map) => {
	if (!dynamicFilters.value.some((f) => map.has(f.fieldname) && f.label === f.fieldname)) return;
	dynamicFilters.value = dynamicFilters.value.map((f) => {
		const meta = map.get(f.fieldname);
		if (!meta || f.label !== f.fieldname) return f;
		return {
			...f,
			label: meta.label || f.label,
			fieldtype: meta.fieldtype || f.fieldtype,
			options: meta.options || f.options,
		};
	});
});

const serverFilters = computed(() => {
	const filters = [...props.baseFilters];
	// Auto company-scope: when the doctype has a `company` field, scope the list to the
	// switcher's working company — unless the caller already handles company itself (its own
	// filter chip / base filter). Re-queries on switch via the serverFilters watch below.
	const callerHandlesCompany =
		props.baseFilters.some((f) => Array.isArray(f) && f[0] === "company") ||
		Object.values(props.filterFieldMap || {}).some(
			(spec) => spec === "company" || spec?.field === "company"
		);
	if (
		!callerHandlesCompany &&
		fieldMetaMap.value.has("company") &&
		companyScopeFilter.value.length
	) {
		filters.push(...companyScopeFilter.value);
	}
	for (const [key, value] of Object.entries(props.filterValues || {})) {
		if (!value) continue;
		const spec = props.filterFieldMap?.[key];
		if (!spec) continue;
		// A spec is either a fieldname string (equality) or { field, op, like } —
		// the latter lets a filter target a text field with a `like %value%`. like: "json"
		// matches one whole element of a JSON list (e.g. `_assign`): `%"value"%`, so
		// al@x.com doesn't also match sal@x.com.
		if (typeof spec === "string") {
			filters.push([spec, "=", value]);
		} else if (spec.field) {
			let v = value;
			if (spec.like === "json") v = `%"${String(value).replace(/[\\%_]/g, "\\$&")}"%`;
			else if (spec.like) v = `%${value}%`;
			filters.push([spec.field, spec.op || "=", v]);
		}
	}
	for (const f of dynamicFilters.value) {
		const sf = toServerFilter(f);
		if (sf) filters.push(sf);
	}
	filters.push(...presetFilters());
	return filters;
});

// Link-search: the IDs of linked records whose title matches the search text, per rule.
const linkMatches = ref({}); // rule.field -> [ids]
watchDebounced(
	() => search.value.trim(),
	async (term) => {
		if (!props.paginated || !term || !props.linkSearch.length) {
			linkMatches.value = {};
			return;
		}
		const next = {};
		await Promise.all(
			props.linkSearch.map(async (rule) => {
				try {
					const rows = await frappeRequest({
						url: "frappe.client.get_list",
						params: {
							doctype: rule.doctype,
							fields: ["name"],
							filters: [[rule.titleField, "like", `%${term}%`]],
							limit_page_length: 50,
						},
					});
					next[rule.field] = (rows || []).map((r) => r.name);
				} catch {
					next[rule.field] = [];
				}
			})
		);
		if (term === search.value.trim()) linkMatches.value = next;
	},
	{ debounce: 250 }
);

const serverOrFilters = computed(() => {
	const term = search.value.trim();
	if (!props.paginated || !term) return [];

	const own = props.searchFields
		.filter((fieldname) => fieldMetaMap.value.has(fieldname))
		.map((fieldname) => [fieldname, "like", `%${term}%`]);
	const linked = props.linkSearch
		.filter((rule) => linkMatches.value[rule.field]?.length)
		.map((rule) => [rule.field, "in", linkMatches.value[rule.field]]);
	return [...own, ...linked];
});

const sortableFields = computed(() => {
	const base = new Set();
	const sortFieldFromMeta = meta.value?.sort_field;
	if (sortFieldFromMeta && fieldMetaMap.value.has(sortFieldFromMeta)) {
		base.add(sortFieldFromMeta);
	}

	const sortableTypes = new Set([
		"Date",
		"Datetime",
		"Currency",
		"Float",
		"Int",
		"Percent",
		"Data",
		"Link",
		"Select",
		"Check",
	]);
	for (const fieldname of resolvedFields.value) {
		const field = fieldMetaMap.value.get(fieldname);
		if (!field) continue;
		if (sortableTypes.has(field.fieldtype)) {
			base.add(fieldname);
		}
	}

	base.add("modified");
	base.add("creation");

	const options = Array.from(base).map((fieldname) => {
		const field = fieldMetaMap.value.get(fieldname);
		return {
			value: fieldname,
			label: field?.label || fieldname,
		};
	});
	// The columns an installed app adds are real fields of this doctype, so the server can sort by
	// them: offer them in the sort control under the label the extension gave the column.
	for (const column of listColumns(props.doctype)) {
		const field = fieldMetaMap.value.get(column.field);
		if (!field || !sortableTypes.has(field.fieldtype) || base.has(column.field)) continue;
		options.push({ value: column.field, label: column.label || field.label || column.field });
	}
	return options;
});

const resource = useDocTypeList(props.doctype, {
	fields: props.fieldOrder,
	filters: serverFilters.value,
	orFilters: serverOrFilters.value,
	orderBy: props.initialOrderBy || "modified desc",
	pageLength: props.paginated ? currentPageSize.value : props.pageLength,
	start: props.paginated ? 0 : 0,
	cache: props.cacheKey || `doctype-list:${props.doctype}`,
	auto: false,
	// A failed list read (denied doctype, invalid field, backend error) is shown by the request
	// that made it (fetchCurrentPage). This handler only keeps frappe-ui's global
	// fallbackErrorHandler from firing as well.
	onError: () => {},
});

const parsedDefaultOrder = computed(() => {
	if (props.initialOrderBy) {
		const [field = "modified", direction = "desc"] = props.initialOrderBy.split(/\s+/);
		return { field, direction: direction.toLowerCase() === "asc" ? "asc" : "desc" };
	}

	// Default to `modified desc` so the most recently updated record is always on top —
	// regardless of the doctype's own meta sort_field (which can be creation, a name, etc.).
	// Every doctype has `modified`, so this is always valid; a view wanting a different
	// default passes `initialOrderBy` explicitly.
	return { field: "modified", direction: "desc" };
});

watch(
	parsedDefaultOrder,
	(next) => {
		if (!sortField.value) {
			sortField.value = next.field;
			sortDirection.value = next.direction;
		}
	},
	{ immediate: true }
);

const activeOrderBy = computed(() => `${sortField.value || "modified"} ${sortDirection.value}`);
const hasNextPage = computed(() => !!resource.hasNextPage);

const backendRangeStart = computed(() => {
	if (!props.paginated) return 0;
	const length = resource.data?.length ?? 0;
	if (!length) return 0;
	return (currentPage.value - 1) * currentPageSize.value + 1;
});

const backendRangeEnd = computed(() => {
	if (!props.paginated) return 0;
	const length = resource.data?.length ?? 0;
	if (!length) return 0;
	return backendRangeStart.value + length - 1;
});

async function fetchCurrentPage(resetPage = false) {
	if (resetPage) currentPage.value = 1;

	const start = props.paginated ? (currentPage.value - 1) * currentPageSize.value : 0;

	const pageLength = props.paginated ? currentPageSize.value : props.pageLength;

	resource.update({
		doctype: props.doctype,
		fields: resolvedFields.value,
		filters: serverFilters.value,
		orFilters: serverOrFilters.value,
		orderBy: activeOrderBy.value,
		start,
		pageLength,
	});

	// frappe-ui list resource appends rows when start > 0 by default;
	// reset local list data so each request represents one page.
	if (props.paginated && start > 0) {
		resource.setData([]);
	}

	// A failed list read (a denied doctype, an invalid field, a backend error) must not
	// escalate to an uncaught promise rejection — the callers below fire this without
	// awaiting. The list resource's own fetch() discards its promise, and its reload() asks
	// for "every row loaded so far, from row 1" (start 0, pageLength = rows already loaded:
	// 0 after the reset above, which Frappe reads as no limit), so page 2 came back as every
	// remaining record. The underlying request (resource.list.fetch) reads the start and page
	// length set above and returns an awaitable promise, so this try/catch catches its error.
	// The error is captured into `listError` and shown as a message (mirrors fetchCount).
	//
	// Several watchers can each start a read while an earlier one is still in flight (filters,
	// sort, page, the meta arriving), and frappe-ui doesn't cancel the earlier one. Only the
	// newest read may set or clear the error, so a superseded read that fails late can't put
	// "Couldn't load this list" over rows a newer read loaded.
	const seq = ++listRequestSeq;
	const showError = (err) => {
		if (seq !== listRequestSeq) return;
		listError.value = err;
		console.warn("[buildsuite] Failed to fetch list", err);
	};
	try {
		listError.value = null;
		const data = await resource.list.fetch(null, { onError: showError });
		if (seq === listRequestSeq && !resource.list.error) listError.value = null;
		return data;
	} catch (err) {
		showError(err);
		return undefined;
	}
}

// Real total count of matching records (respects filters + search + permissions),
// so the pager shows "1-10 of 47" instead of a lookahead estimate. Falls back to
// the estimate (totalCount stays null) if the count call fails.
async function fetchCount() {
	if (!props.paginated) return;
	if ((import.meta.env.VITE_DATA_MODE || "remote") === "local") {
		totalCount.value = resource.data?.length ?? 0;
		return;
	}
	try {
		const body = new URLSearchParams();
		body.set("doctype", props.doctype);
		body.set("filters", JSON.stringify(serverFilters.value));
		if (serverOrFilters.value.length) {
			body.set("or_filters", JSON.stringify(serverOrFilters.value));
		}
		const res = await fetch("/api/method/frappe.desk.reportview.get_count", {
			method: "POST",
			credentials: "include",
			headers: {
				"Content-Type": "application/x-www-form-urlencoded",
				Accept: "application/json",
				"X-Frappe-CSRF-Token": window.csrf_token || "",
			},
			body: body.toString(),
		});
		if (!res.ok) throw new Error(`get_count failed with status ${res.status}`);
		const payload = await res.json();
		totalCount.value = Number(payload?.message) || 0;
	} catch (err) {
		totalCount.value = null; // fall back to the lookahead estimate
		console.warn("[buildsuite] Failed to fetch list count", err);
	}
}

watch(
	() => JSON.stringify(serverFilters.value),
	() => {
		fetchCurrentPage(true);
		fetchCount();
	}
);

watch(
	() => JSON.stringify(serverOrFilters.value),
	() => {
		fetchCurrentPage(true);
		fetchCount();
	}
);

watch(
	() => resolvedFields.value.join(","),
	(next, prev) => {
		if (!prev || next === prev) return;
		fetchCurrentPage(true);
	}
);

watch(activeOrderBy, (next, prev) => {
	if (!next || next === prev) return;
	fetchCurrentPage(true);
});

watch(
	() => props.doctype,
	() => {
		loadMeta();
		fetchCurrentPage(true);
		fetchCount();
	}
);

watch(
	() => props.pageSize,
	(next) => {
		if (!props.paginated) return;
		const parsed = Number(next);
		if (!Number.isFinite(parsed) || parsed <= 0) return;
		currentPageSize.value = parsed;
		fetchCurrentPage(true);
	}
);

loadMeta();
fetchCurrentPage(true);
fetchCount();

function getColumnValue(row, column) {
	if (!column) return null;
	if (Array.isArray(column.fields) && column.fields.length) {
		return column.fields.map((fieldname) => row?.[fieldname]);
	}
	return row?.[column.key];
}

function formatValue(row, fieldname, column = null) {
	const value = row?.[fieldname];
	if (value === null || value === undefined || value === "") return "—";

	const fieldtype = fieldMetaMap.value.get(fieldname)?.fieldtype;
	if (fieldtype === "Date" || fieldtype === "Datetime") {
		return fmtDate(value);
	}
	if (fieldtype === "Check") {
		return value ? "Yes" : "No";
	}
	if (
		fieldtype === "Currency" ||
		fieldtype === "Float" ||
		fieldtype === "Int" ||
		fieldtype === "Percent"
	) {
		const number = Number(value);
		return Number.isFinite(number) ? number.toLocaleString(undefined, LATN) : value;
	}

	return value;
}

function resolvePreset(column) {
	if (!column) return "";
	if (typeof column.renderer === "string") return column.renderer;
	return column.preset || "";
}

function getTimelineValues(row, column) {
	const [startField = "expected_start_date", endField = "expected_end_date"] =
		column?.fields || [];
	return {
		start: row?.[startField],
		end: row?.[endField],
	};
}

function renderPresetText(row, column) {
	const preset = resolvePreset(column);
	if (preset === "timeline") {
		const { start, end } = getTimelineValues(row, column);
		if (!start && !end) return "—";
		return `${start ? fmtDate(start) : "—"} -> ${end ? fmtDate(end) : "—"}`;
	}

	if (preset === "progress") {
		const value = Number(row?.[column.key]);
		return Number.isFinite(value) ? `${value}%` : "—";
	}

	return formatValue(row, column.key, column);
}

function hasComponentRenderer(column) {
	return !!column?.renderer && typeof column.renderer !== "string";
}

function getRendererProps(row, column) {
	return {
		row,
		column,
		value: getColumnValue(row, column),
		meta: fieldMetaMap.value.get(column.key) || null,
		...(column?.rendererProps || {}),
	};
}

defineExpose({ reload: () => fetchCurrentPage(false) });

function progressValue(row, column) {
	const value = Number(row?.[column.key]);
	if (!Number.isFinite(value)) return 0;
	return Math.max(0, Math.min(100, value));
}

function progressTone(row, column) {
	const value = progressValue(row, column);
	if (value >= 100) return "bg-success-500";
	if (value >= 50) return "bg-info-500";
	return "bg-warning-500";
}

const filteredRows = computed(() => {
	const rows = resource.data || [];
	if (props.paginated) return rows;

	const term = search.value.trim().toLowerCase();
	if (!term) return rows;

	return rows.filter((row) => {
		return props.searchFields.some((fieldname) => {
			const raw = row?.[fieldname];
			if (raw === null || raw === undefined) return false;
			return String(raw).toLowerCase().includes(term);
		});
	});
});

watch(
	() => filteredRows.value.length,
	(n) => emit("count-change", n),
	{ immediate: true }
);

// The current page's rows, for a parent that layers derived data on them (e.g. BOQ actuals).
watch(
	() => resource.data,
	(rows) => emit("rows-change", rows || []),
	{ immediate: true }
);

const estimatedTotalRows = computed(() => {
	if (!props.paginated) return filteredRows.value.length;
	if (hasNextPage.value) {
		return currentPage.value * currentPageSize.value + 1;
	}
	return backendRangeEnd.value;
});

// Prefer the real count; fall back to the lookahead estimate while it's loading
// or if the count call failed, so the pager keeps working.
const effectiveTotalRows = computed(() =>
	totalCount.value != null ? totalCount.value : estimatedTotalRows.value
);
watch(effectiveTotalRows, (n) => emit("total-change", n), { immediate: true });
// The search box, for a parent whose summary figures should follow it (register subtitles).
watch(search, (value) => emit("search-change", value));

// Whether DeskList draws its pager — the same rule (DeskList.showPagination): a server-paged list
// once it has more rows than the smallest page size, or is already past page 1.
const pagerShown = computed(
	() =>
		props.paginated &&
		(currentPage.value > 1 || effectiveTotalRows.value > Math.min(...props.pageSizeOptions))
);
const listCountText = computed(() => {
	if (!props.paginated) {
		return __("{0} of {1}", [filteredRows.value.length, resource.data?.length ?? 0]);
	}

	if (!filteredRows.value.length) return __("0 records");
	if (totalCount.value != null) {
		return __("{0}-{1} of {2} records", [
			backendRangeStart.value,
			backendRangeEnd.value,
			totalCount.value,
		]);
	}
	return __("{0}-{1} records", [backendRangeStart.value, backendRangeEnd.value]);
});

function onPageChange(page) {
	const parsed = Number(page);
	if (!Number.isFinite(parsed) || parsed <= 0 || parsed === currentPage.value) return;
	currentPage.value = parsed;
	fetchCurrentPage(false);
}

function onPageSizeChange(value) {
	const parsed = Number(value);
	if (!Number.isFinite(parsed) || parsed <= 0) return;
	if (parsed === currentPageSize.value) return;
	currentPageSize.value = parsed;
	fetchCurrentPage(true);
}
</script>

<template>
	<div class="relative">
		<div v-if="metaError" class="mb-2 text-xs text-danger-600">
			{{ __("Failed to load {0} metadata.", [doctype]) }}
		</div>
		<div v-if="listError" class="mb-2 text-xs text-danger-600">
			{{ __("Couldn't load this list. Please adjust your filters or try again.") }}
		</div>

		<!-- Dynamic filter editor (Frappe-style field/condition/value builder) -->
		<template v-if="filterEditorOpen">
			<div class="fixed inset-0 z-30" @click="filterEditorOpen = false"></div>
			<div class="absolute start-0 top-12 z-40">
				<DeskFilterEditor
					:fields="filterableFields"
					:initial="editingFilterIndex >= 0 ? dynamicFilters[editingFilterIndex] : null"
					@apply="onFilterApply"
					@cancel="filterEditorOpen = false"
				/>
			</div>
		</template>

		<DeskList
			v-model="search"
			:show-count="false"
			:rows="filteredRows"
			:columns="resolvedColumns"
			:ext-doctype="doctype"
			:row-key="rowKey"
			:loading="resource.loading || false"
			:paginated="paginated"
			:page-size="currentPageSize"
			:page-size-options="pageSizeOptions"
			:server-paginated="paginated"
			:current-page="currentPage"
			:total-rows="effectiveTotalRows"
			:search-placeholder="searchPlaceholder"
			:compact="compact"
			:sort-field="sortField"
			:sort-direction="sortDirection"
			:sort-options="sortableFields"
			@row-click="(row) => emit('row-click', row)"
			@update:sort-field="sortField = $event"
			@update:sort-direction="sortDirection = $event"
			@page-change="onPageChange"
			@page-size-change="onPageSizeChange"
			@add-filter="openFilterEditor"
		>
			<template #filter-chips>
				<slot
					name="filter-chips"
					:resource="resource"
					:meta="meta"
					:meta-loading="metaLoading"
					:fields="resolvedFields"
				/>
				<button
					v-for="preset in extPresets"
					:key="preset.key"
					type="button"
					data-test="ext-list-filter"
					:data-preset="preset.key"
					:aria-pressed="activePresets.includes(preset.key)"
					class="text-[11px] px-2 py-0.5 border rounded-full"
					:class="
						activePresets.includes(preset.key)
							? 'bg-brand-50 border-brand-300 text-brand-800'
							: 'border-ink-200 text-ink-600 hover:bg-ink-50'
					"
					@click="togglePreset(preset.key)"
				>
					{{ preset.label }}
				</button>
				<span
					v-for="(f, i) in dynamicFilters"
					:key="i"
					class="cursor-pointer"
					:title="__('Click to edit')"
					@click="editFilter(i)"
				>
					<DeskFilterChip :label="chipLabel(f)" @remove="removeFilter(i)" />
				</span>
				<button
					v-if="dynamicFilters.length"
					type="button"
					class="text-[11px] text-ink-500 hover:text-ink-800 px-1"
					@click="clearFilters"
				>
					{{ __("Clear") }}
				</button>
			</template>

			<template #actions>
				<slot name="actions" />
			</template>

			<template
				v-for="column in resolvedColumns"
				:key="column.key"
				#[`cell-${column.key}`]="slotProps"
			>
				<slot :name="`cell-${column.key}`" v-bind="slotProps">
					<component
						:is="column.renderer"
						v-if="hasComponentRenderer(column)"
						v-bind="getRendererProps(slotProps.row, column)"
					/>

					<template v-else-if="resolvePreset(column) === 'status'">
						<StatusBadge
							v-if="
								typeof slotProps.row?.[column.key] === 'string' &&
								slotProps.row?.[column.key].trim()
							"
							:status="slotProps.row?.[column.key]"
							:status-class-map="column.statusClassMap || {}"
						/>
						<span v-else>—</span>
					</template>

					<div
						v-else-if="resolvePreset(column) === 'progress'"
						class="flex items-center justify-end gap-2"
					>
						<div
							class="w-16 h-1.5 bg-ink-100 overflow-hidden"
							style="border-radius: 2px"
						>
							<div
								class="h-full"
								:class="progressTone(slotProps.row, column)"
								:style="`width:${progressValue(slotProps.row, column)}%`"
							></div>
						</div>
						<span class="text-xs text-ink-700 tabular-nums w-8 text-end">{{
							renderPresetText(slotProps.row, column)
						}}</span>
					</div>

					<span
						v-else-if="resolvePreset(column) === 'timeline'"
						class="text-xs text-ink-500 whitespace-nowrap"
						>{{ renderPresetText(slotProps.row, column) }}</span
					>

					<div
						v-else-if="resolvePreset(column) === 'icon'"
						class="flex items-center justify-center"
					>
						<svg
							class="w-4 h-4 text-ink-400"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="1.8"
							stroke-linecap="round"
							stroke-linejoin="round"
							v-html="
								getWorkspaceIconPath(
									column.iconFn ? column.iconFn(slotProps.row) : 'file'
								)
							"
						/>
					</div>

					<bdi v-else>{{ formatValue(slotProps.row, column.key, column) }}</bdi>
				</slot>
			</template>

			<template #empty>
				<slot name="empty">
					<div class="text-sm text-ink-500">{{ emptyMessage }}</div>
				</slot>
			</template>
		</DeskList>

		<!-- The count line only when the list has no pager: the pager's own "Showing 1–10 of N"
		     already says it (two counts read as a mistake). -->
		<div v-if="!pagerShown" class="mt-2 text-xs text-ink-500 tabular-nums">
			{{ listCountText }}
		</div>
	</div>
</template>

// Committed and Actual figures for BoqDetailView's tree, and the two drill-downs behind them.
// Loads per project (the BOQ's project) and resets when the project changes.
import { ref, watch } from "vue";
import {
	getCommittedByCostCode,
	getCommittedByCostItem,
	getCommittedForCode,
	getCommittedForItem,
} from "@/data/subcontractApi";
import { getPoUncodedCommitted } from "@/data/procurementApi";
import * as boqApi from "@/utils/boqApi";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

export function useBoqCosts(projectId) {
	// === Committed (open subcontractor work orders) ===
	// Committed on a group row: the submitted PO + WO line amounts coded to the group's cost code.
	// On an item row: the lines coded to that item (a line coded to the group alone shows only on
	// the group).
	const committedMap = ref({}); // { cost_code_group: amount }
	const itemCommittedMap = ref({}); // { boq item code: amount }
	// Material ordered on the project with no cost code: in no group's Committed. A cost code is
	// optional on a PO line, so the remainder is stated under the tree rather than quietly missing.
	const uncodedCommitted = ref(0);
	watch(
		projectId,
		async (pid) => {
			committedMap.value = {};
			itemCommittedMap.value = {};
			uncodedCommitted.value = 0;
			if (!pid) return;
			try {
				committedMap.value = (await getCommittedByCostCode(pid)) || {};
			} catch {
				committedMap.value = {};
			}
			try {
				itemCommittedMap.value = (await getCommittedByCostItem(pid)) || {};
			} catch {
				itemCommittedMap.value = {};
			}
			try {
				uncodedCommitted.value = Number(await getPoUncodedCommitted(pid)) || 0;
			} catch {
				uncodedCommitted.value = 0;
			}
		},
		{ immediate: true }
	);
	function groupCommitted(group) {
		return committedMap.value[group.code] || 0;
	}
	function itemCommitted(item) {
		return itemCommittedMap.value[item.code] || 0;
	}

	// Committed drill-down — the submitted PO + Subcontractor WO lines behind a group's Committed
	// figure (the counterpart to the Actual drill-down).
	const committedDrill = ref(null);
	async function openGroupCommitted(group) {
		const pid = projectId();
		if (!pid || !groupCommitted(group)) return;
		await openCommittedDrill(
			`${group.code} · ${group.name || group.groupName || ""}`.trim(),
			() => getCommittedForCode(pid, group.code)
		);
	}
	async function openItemCommitted(item) {
		const pid = projectId();
		if (!pid || !itemCommitted(item)) return;
		await openCommittedDrill(`${item.code} · ${(item.description || "").slice(0, 60)}`, () =>
			getCommittedForItem(pid, item.code)
		);
	}
	async function openCommittedDrill(title, load) {
		committedDrill.value = {
			title,
			subtitle: __("Committed — submitted orders against this cost code"),
			entries: [],
			total: 0,
			loading: true,
		};
		try {
			const res = await load();
			committedDrill.value = {
				...committedDrill.value,
				entries: res.entries || [],
				total: res.total || 0,
				loading: false,
			};
		} catch (err) {
			showToast(err.message || __("Failed to load committed"), "error");
			committedDrill.value = null;
		}
	}
	function closeCommittedDrill() {
		committedDrill.value = null;
	}

	// === Actual — the cost-code actuals log ===
	// Real spend reaches the BOQ through the cost code (Material Consumption + Subcontractor Bill +
	// Expense Entry + Journal Entry + Machinery Usage), resolved by code against this project. The Actual column and the per-code
	// drill-down both read this one summary, so the row figure and the modal total always reconcile
	// (one calculation path — R2). Derived live from submitted docs, so a cancelled source drops
	// out for free (R3).
	const EMPTY_SUMMARY = { by_group: {}, by_item: {}, total: 0 };
	const actualsSummary = ref({ ...EMPTY_SUMMARY });
	watch(
		projectId,
		async (pid) => {
			actualsSummary.value = { ...EMPTY_SUMMARY };
			if (!pid) return;
			try {
				actualsSummary.value = (await boqApi.getActualsSummary(pid)) || {
					...EMPTY_SUMMARY,
				};
			} catch {
				actualsSummary.value = { ...EMPTY_SUMMARY };
			}
		},
		{ immediate: true }
	);
	function groupActual(group) {
		return actualsSummary.value.by_group[group.code]?.actual || 0;
	}
	function itemActual(item) {
		return actualsSummary.value.by_item[item.code]?.actual || 0;
	}
	// Coverage: how much of a group's actual is tracked at item level vs coded to the group only —
	// so a partly coded group is never mistaken for a fully attributed one.
	function groupCoverage(group) {
		const g = actualsSummary.value.by_group[group.code];
		if (!g || !g.actual) return null;
		return { actual: g.actual, itemCoded: g.item_coded, groupCoded: g.group_coded };
	}

	// ===== Actuals drill-down (R1) — click a group / item Actual to open the contributing
	// source documents. A group rolls up every line carrying its code (item-coded + group-coded);
	// an item shows only its own lines. Each entry links to the source document it was derived from.
	const actualsDrill = ref(null); // null | { title, subtitle, entries, total, loading }
	async function openActualsDrill({ groupCode = null, itemCode = null, title, subtitle }) {
		const pid = projectId();
		if (!pid || (!groupCode && !itemCode)) return;
		actualsDrill.value = { title, subtitle, entries: [], total: 0, loading: true };
		try {
			const res = await boqApi.getActualsForCode(pid, groupCode, itemCode);
			actualsDrill.value = {
				title,
				subtitle,
				entries: res.entries || [],
				total: res.total || 0,
				loading: false,
			};
		} catch (err) {
			showToast(err.message || __("Failed to load actuals"), "error");
			actualsDrill.value = null;
		}
	}
	function openGroupActuals(group) {
		if (!groupActual(group)) return;
		openActualsDrill({
			groupCode: group.code,
			title: `${group.code} · ${group.name || group.groupName || ""}`.trim(),
			subtitle: __("Group actual — contributing documents"),
		});
	}
	function openItemActuals(item) {
		if (!itemActual(item)) return;
		openActualsDrill({
			itemCode: item.code,
			title: `${item.code} · ${(item.description || "").slice(0, 60)}`,
			subtitle: __("Item actual — contributing documents"),
		});
	}
	function closeActualsDrill() {
		actualsDrill.value = null;
	}

	return {
		uncodedCommitted,
		groupCommitted,
		itemCommitted,
		committedDrill,
		openGroupCommitted,
		openItemCommitted,
		closeCommittedDrill,
		actualsSummary,
		groupActual,
		itemActual,
		groupCoverage,
		actualsDrill,
		openGroupActuals,
		openItemActuals,
		closeActualsDrill,
	};
}

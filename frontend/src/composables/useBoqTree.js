// BOQ tree state for BoqDetailView: the Group → Item → Sub-item lookups, expand / collapse, and
// the tree search (path-only filter + auto-expand). The view owns the data; this only derives
// from the camelCase groups / items / sub-items it passes in.
import { computed, ref } from "vue";

export function useBoqTree(groups, allItems, allSubs) {
	function boqItemsByGroup(groupId) {
		return allItems.value.filter((i) => i.groupId === groupId);
	}
	function boqSubItemsByItem(itemId) {
		return allSubs.value.filter((s) => s.itemId === itemId);
	}

	const expandedGroups = ref({});
	const expandedItems = ref({});

	function toggleGroup(id) {
		expandedGroups.value[id] = !expandedGroups.value[id];
	}
	function toggleItem(id) {
		expandedItems.value[id] = !expandedItems.value[id];
	}
	function expandAll() {
		groups.value.forEach((g) => (expandedGroups.value[g.id] = true));
		allItems.value.forEach((i) => (expandedItems.value[i.id] = true));
	}
	function collapseAll() {
		expandedGroups.value = {};
		expandedItems.value = {};
	}

	// ===== Tree search (path-only filter + auto-expand) =====
	// Filters the Group → Item → Sub-item tree to only the rows on a matching path:
	// a match keeps itself + its ancestors and hides sibling/other content. Manual
	// expand state is preserved (not mutated) so clearing the term restores the tree.
	const search = ref("");
	const searchTerm = computed(() => search.value.trim().toLowerCase());
	const searching = computed(() => !!searchTerm.value);

	function matchGroup(g) {
		const t = searchTerm.value;
		return (
			(g.code || "").toLowerCase().includes(t) || (g.name || "").toLowerCase().includes(t)
		);
	}
	function matchItem(item) {
		const t = searchTerm.value;
		return (
			(item.code || "").toLowerCase().includes(t) ||
			(item.description || "").toLowerCase().includes(t) ||
			(item.unit || "").toLowerCase().includes(t)
		);
	}
	function matchSub(si) {
		const t = searchTerm.value;
		return (
			(si.description || "").toLowerCase().includes(t) ||
			(si.rateMasterId || "").toLowerCase().includes(t)
		);
	}

	// One pass builds the visible + matched id sets. Rule: a row is visible if it
	// matches OR has a visible descendant. Null when no search term is active.
	const filterState = computed(() => {
		if (!searching.value) return null;
		const visGroups = new Set(),
			visItems = new Set(),
			visSubs = new Set();
		const mGroups = new Set(),
			mItems = new Set(),
			mSubs = new Set();
		for (const g of groups.value) {
			let groupHasVisChild = false;
			const gm = matchGroup(g);
			if (gm) mGroups.add(g.id);
			for (const item of boqItemsByGroup(g.id)) {
				let itemHasVisChild = false;
				const im = matchItem(item);
				if (im) mItems.add(item.id);
				for (const si of boqSubItemsByItem(item.id)) {
					if (matchSub(si)) {
						visSubs.add(si.id);
						mSubs.add(si.id);
						itemHasVisChild = true;
					}
				}
				if (im || itemHasVisChild) {
					visItems.add(item.id);
					groupHasVisChild = true;
				}
			}
			if (gm || groupHasVisChild) visGroups.add(g.id);
		}
		return {
			visGroups,
			visItems,
			visSubs,
			mGroups,
			mItems,
			mSubs,
			matchCount: mGroups.size + mItems.size + mSubs.size,
		};
	});

	// Effective expansion: derived (force-open the path) while searching, manual otherwise.
	function groupExpanded(g) {
		return searching.value
			? !!filterState.value?.visGroups.has(g.id)
			: !!expandedGroups.value[g.id];
	}
	function itemExpanded(item) {
		return searching.value
			? !!filterState.value?.visItems.has(item.id)
			: !!expandedItems.value[item.id];
	}

	// Filtered row lists for the template (full lists when not searching).
	const visibleGroupsList = computed(() =>
		searching.value
			? groups.value.filter((g) => filterState.value?.visGroups.has(g.id))
			: groups.value
	);
	function visibleItemsFor(g) {
		const items = boqItemsByGroup(g.id);
		return searching.value
			? items.filter((i) => filterState.value?.visItems.has(i.id))
			: items;
	}
	function visibleSubsFor(item) {
		const subs = boqSubItemsByItem(item.id);
		return searching.value ? subs.filter((si) => filterState.value?.visSubs.has(si.id)) : subs;
	}

	function groupTotals(groupId) {
		const items = boqItemsByGroup(groupId);
		const planned = items.reduce((a, i) => a + (i.plannedAmount || 0), 0);
		const actual = items.reduce((a, i) => a + (i.actualAmount || 0), 0);
		return { planned, actual, count: items.length };
	}

	return {
		boqItemsByGroup,
		boqSubItemsByItem,
		expandedGroups,
		expandedItems,
		toggleGroup,
		toggleItem,
		expandAll,
		collapseAll,
		search,
		searching,
		filterState,
		groupExpanded,
		itemExpanded,
		visibleGroupsList,
		visibleItemsFor,
		visibleSubsFor,
		groupTotals,
	};
}

// Shared grid for the tree header + group / item / sub-item rows so every level lines up.
// Without it the rows have no column template and collapse. The first column is 48px: a 20px
// expand button with room for its touch area, and a group's items step 16px in from it
// (chevron and code) so an item reads as inside its group. Descriptions stay aligned.
export const BOQ_TREE_GRID_STYLE =
	"grid-template-columns: 48px 80px minmax(240px, 1fr) 80px 90px 100px 110px 120px 110px 110px 120px 80px 110px; min-width: 1380px;";

// With no actual cost yet the variance is -100%: nothing has been spent, which is not a saving,
// so it stays neutral rather than green.
export function variancePill(pct, actual) {
	if (!actual || Math.abs(pct) < 0.5) return "text-ink-500";
	return pct > 0 ? "text-danger-700" : "text-success-700";
}
export function pctOf(part, whole) {
	return whole ? (part / whole) * 100 : 0;
}

// A Field list read a page at a time, searched on the server (buildsuite_core/utils/field_paging).
//
//   const list = usePagedList((args) => getSomething({ project, ...args }))
//   list.rows / list.total / list.hasMore / list.loading / list.loadingMore / list.error
//   list.search     v-model for the search box: typing reloads from the first page (debounced), so
//                   a search finds a match anywhere in the list, not only in the loaded rows
//   list.load()     (re)load the first page; list.loadMore() appends the next page
//
// fetchPage({ start, page_length, search }) must resolve to { rows, has_more, total }.
import { ref, watch } from "vue";

export const FIELD_PAGE_LENGTH = 20;

export function usePagedList(
	fetchPage,
	{ pageLength = FIELD_PAGE_LENGTH, debounceMs = 300 } = {}
) {
	const rows = ref([]);
	const total = ref(0);
	const hasMore = ref(false);
	const loading = ref(false);
	const loadingMore = ref(false);
	const loaded = ref(false);
	const error = ref("");
	const search = ref("");
	let seq = 0;

	async function fetch(start) {
		return fetchPage({ start, page_length: pageLength, search: search.value.trim() });
	}

	async function load() {
		const mine = ++seq;
		loading.value = true;
		error.value = "";
		try {
			const page = await fetch(0);
			if (mine !== seq) return;
			rows.value = page?.rows || [];
			total.value = page?.total ?? rows.value.length;
			hasMore.value = Boolean(page?.has_more);
			loaded.value = true;
		} catch (err) {
			if (mine === seq) error.value = err.message;
		} finally {
			if (mine === seq) loading.value = false;
		}
	}

	async function loadMore() {
		if (!hasMore.value || loadingMore.value || loading.value) return;
		const mine = seq;
		loadingMore.value = true;
		try {
			const page = await fetch(rows.value.length);
			if (mine !== seq) return; // a new search started meanwhile
			rows.value = [...rows.value, ...(page?.rows || [])];
			total.value = page?.total ?? total.value;
			hasMore.value = Boolean(page?.has_more);
		} catch (err) {
			if (mine === seq) error.value = err.message;
		} finally {
			loadingMore.value = false;
		}
	}

	let timer = null;
	watch(search, () => {
		clearTimeout(timer);
		timer = setTimeout(load, debounceMs);
	});

	return { rows, total, hasMore, loading, loadingMore, loaded, error, search, load, loadMore };
}

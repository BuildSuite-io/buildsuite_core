// The filters of Project Finance › Payments, shared by its two tabs (posted payments, and those in
// review) so both filter the same way.
//
// `rows` is a getter or ref of
//   { type, dir ('in' | 'out'), party, account, ref, date, amount,
//     extra (more text to search, optional) }
import { reactive, computed, toValue } from "vue";

const EMPTY = {
	search: "",
	type: "",
	dir: "",
	account: "",
	party: "",
	from: "",
	to: "",
	min: "",
	max: "",
};

export function matchesPayment(m, f) {
	const term = String(f.search || "")
		.trim()
		.toLowerCase();
	return (
		(!f.dir || m.dir === f.dir) &&
		(!f.account || m.account === f.account) &&
		(!f.type || m.type === f.type) &&
		(!f.party || m.party === f.party) &&
		(!f.from || m.date >= f.from) &&
		(!f.to || m.date <= f.to) &&
		(f.min === "" || m.amount >= (Number(f.min) || 0)) &&
		(f.max === "" || m.amount <= (Number(f.max) || Infinity)) &&
		(!term ||
			[m.type, m.party, m.account, m.ref, m.extra].some((v) =>
				String(v || "")
					.toLowerCase()
					.includes(term)
			))
	);
}

function distinct(rows, key) {
	return [...new Set(rows.map((m) => m[key]).filter(Boolean))].sort((a, b) =>
		a.localeCompare(b)
	);
}

export function usePaymentFilters(rows) {
	const f = reactive({ ...EMPTY });
	const filtered = computed(() => toValue(rows).filter((m) => matchesPayment(m, f)));
	const sum = (dir) =>
		filtered.value.filter((m) => m.dir === dir).reduce((a, m) => a + m.amount, 0);
	return {
		f,
		filtered,
		totalIn: computed(() => sum("in")),
		totalOut: computed(() => sum("out")),
		hasFilters: computed(() => Object.keys(EMPTY).some((k) => f[k] !== "" && f[k] != null)),
		clearFilters: () => Object.assign(f, EMPTY),
		accountOptions: computed(() => distinct(toValue(rows), "account")),
		partyOptions: computed(() =>
			distinct(toValue(rows), "party").map((n) => ({ value: n, label: n }))
		),
	};
}

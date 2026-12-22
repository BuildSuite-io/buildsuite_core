// Supplier trades for the procurement pickers (RFQ and Purchase Order). A trade is picked
// first; the supplier picker then shows only the suppliers that sell it.
import { computed, ref } from "vue";
import {
	createConstructionTrade,
	listConstructionTrades,
	supplierTradeMap,
} from "@/data/suppliersApi";

export function useSupplierTrades() {
	// Every enabled trade, for the supplier form's "Add a trade" list.
	const allTrades = ref([]);
	// [{ trade, count }] for the trades that at least one supplier sells, A to Z.
	const tradeOptions = ref([]);
	const selectedTrade = ref("");
	const suppliersByTrade = ref({});
	// Every supplier with its trades and primary contact: [{ name, supplier_name, trades, contact_person, email_id }].
	const suppliers = ref([]);

	async function load() {
		const [trades, rows] = await Promise.all([listConstructionTrades(), supplierTradeMap()]);
		allTrades.value = trades || [];
		suppliers.value = rows || [];
		const byTrade = {};
		for (const r of rows || []) {
			for (const t of r.trades || []) (byTrade[t] ||= []).push(r.name);
		}
		suppliersByTrade.value = byTrade;
		tradeOptions.value = Object.keys(byTrade)
			.sort((a, b) => a.localeCompare(b))
			.map((trade) => ({ trade, count: byTrade[trade].length }));
		// A trade that no longer has suppliers drops out of the choice.
		if (selectedTrade.value && !byTrade[selectedTrade.value]) selectedTrade.value = "";
	}

	// Filter for a supplier picker: none when "All trades", otherwise only that trade's suppliers.
	const supplierFilter = computed(() => {
		if (!selectedTrade.value) return [];
		return [["name", "in", suppliersByTrade.value[selectedTrade.value] || ["__none__"]]];
	});

	// Adds a trade to the master from the supplier form and reloads the lists; resolves to its name.
	async function createTrade(name) {
		const res = await createConstructionTrade(name);
		await load();
		return res.name;
	}

	return {
		load,
		createTrade,
		allTrades,
		tradeOptions,
		selectedTrade,
		supplierFilter,
		suppliers,
	};
}

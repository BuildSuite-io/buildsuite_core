// Which kinds of stock movement the user may record and see. Each Stock Entry purpose has its own
// people (permissions/stock_entry.py, sent in the access context): the site team records a
// Material Issue, stores and procurement a Material Receipt, and so on. The server enforces it;
// this only hides what would be refused.
import { computed } from "vue";
import { useSessionStore } from "@/stores/session";

// The purposes the Stock workspace works with, in the order it shows them.
export const STOCK_ENTRY_PURPOSES = ["Material Issue", "Material Transfer", "Material Receipt"];

export function useStockEntryPurposes() {
	const session = useSessionStore();
	const access = computed(() => session.access?.stockEntryPurposes || { create: [], read: [] });
	const creatable = computed(() =>
		STOCK_ENTRY_PURPOSES.filter((p) => access.value.create.includes(p))
	);
	const readable = computed(() =>
		STOCK_ENTRY_PURPOSES.filter((p) => access.value.read.includes(p))
	);
	const canCreatePurpose = (purpose) => access.value.create.includes(purpose);
	const canReadPurpose = (purpose) => access.value.read.includes(purpose);
	return { creatable, readable, canCreatePurpose, canReadPurpose };
}

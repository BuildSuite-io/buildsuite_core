// Thin wrapper around the buildsuite_core.api.suppliers whitelisted methods
// (Project Finance › Suppliers master). Mirrors data/customersApi.js.
import { serverErrorMessage } from "@/utils/frappeError";

function serverMessage(data, status) {
	const message = serverErrorMessage(data?._server_messages);
	if (message) return message;
	return data?.exception || data?.exc_type || `Request failed (${status})`;
}

async function call(method, args) {
	const res = await fetch(`/api/method/buildsuite_core.api.suppliers.${method}`, {
		method: "POST",
		credentials: "include",
		headers: {
			"Content-Type": "application/json",
			"X-Frappe-CSRF-Token": window.csrf_token || "",
		},
		body: JSON.stringify(args || {}),
	});
	const data = await res.json().catch(() => ({}));
	if (!res.ok) throw new Error(serverMessage(data, res.status));
	return data.message;
}

// Every supplier incl. subcontractors (rows carry is_subcontractor + trade).
export const listSuppliers = () => call("list_suppliers", {});

// PartyFormModal payload → backend params (regular suppliers only; subcontractors
// are managed in the Subcontract module). Contact fields persist onto the Contact.
export const addSupplier = (p) =>
	call("create_supplier", {
		supplier_name: p.name,
		supplier_type: p.type || "Company",
		gstin: p.gstin || "",
		contact_person: p.contactPerson || "",
		phone: p.phone || "",
		email: p.email || "",
		trades: p.trades || [],
	});

export const updateSupplier = (id, p) =>
	call("update_supplier", {
		name: id,
		new_name: p.name,
		supplier_type: p.type || "",
		gstin: p.gstin || "",
		contact_person: p.contactPerson || "",
		phone: p.phone || "",
		email: p.email || "",
		trades: p.trades || [],
	});

// The enabled material trades a supplier can sell (the trade filter and the "Add a trade" list).
export const listMaterialTrades = () => call("list_material_trades", {});
export const createMaterialTrade = (tradeName) =>
	call("create_material_trade", { trade_name: tradeName });
// Every supplier with its trades, for the trade filter on the RFQ and Purchase Order pickers.
export const supplierTradeMap = () => call("supplier_trade_map", {});

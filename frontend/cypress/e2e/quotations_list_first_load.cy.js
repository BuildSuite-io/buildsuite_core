// Sales › Quotations: the first page carries every field its cells show.
//
// The view passes `columns`, which the list only turns into a query once the doctype's meta has
// loaded. Before the fix the first read asked for record names only and was never repeated, so
// every row showed "—", ₹0.00 and "Sent" until a filter was touched.

const asFields = (raw) => (typeof raw === "string" ? JSON.parse(raw || "[]") : raw || []);

describe("Quotations list: first load", () => {
	it("reads every column's fields without touching a filter", () => {
		cy.loginAs("admin");
		cy.intercept("**/api/method/frappe.client.get_list*", (req) => {
			const body = typeof req.body === "string" ? {} : req.body || {};
			if (body.doctype === "Quotation") req.alias = "quotations";
		});
		cy.visitApp("/quotations");
		cy.wait("@quotations").then(({ request, response }) => {
			const fields = asFields(request.body.fields);
			expect(fields).to.include.members(["title", "party_name", "grand_total", "status"]);
			const rows = response.body.message || [];
			if (rows.length) expect(rows[0]).to.have.property("grand_total");
		});
		// No second read is needed for the cells to fill: the rows on screen carry a value.
		cy.contains("tbody tr td", /[₹$€£]|\d/).should("exist");
	});
});

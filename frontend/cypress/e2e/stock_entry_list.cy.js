// Stock Entries list: unset params stay out of GET requests (depends on fix/get-unset-params, not
// yet merged into develop: frontend/src/utils/frappeRequest.js withoutUnsetParams).
//
// The list sends its search / purpose / project / filters as GET params. Before the fix an unset
// one went out as the text "undefined" (filters=undefined), which the server refuses: the list
// opened on an "Invalid filters" toast and no rows. This checks the list loads clean, no request
// carries "=undefined" or "=null", and the purpose filter narrows the rows.
//
// Fixtures: the persona users (buildsuite_core.api.cypress_setup.ensure_cypress_users) and the
// site's own Stock Entries (demo data). Without any, the row checks are skipped; the request
// checks still run.

const api = (method) => `/api/method/${method}`;
const LIST_URL = "**/api/method/buildsuite_core.api.stock_entry.list_stock_entries*";
const PURPOSES = ["Material Issue", "Material Transfer", "Material Receipt"];

function countStockEntries(filters) {
	return cy
		.request(
			`${api("frappe.client.get_count")}?doctype=Stock%20Entry&filters=${encodeURIComponent(
				JSON.stringify(filters || {})
			)}`
		)
		.then(({ body }) => Number(body.message) || 0);
}

function expectCleanRequests() {
	cy.get("@listStockEntries.all").each((call) => {
		expect(call.request.method).to.eq("GET");
		expect(call.request.url, "no unset param").not.to.include("=undefined");
		expect(call.request.url, "no null param").not.to.include("=null");
		expect(call.response.statusCode, "list request status").to.eq(200);
	});
}

describe("Stock Entries list", () => {
	beforeEach(() => {
		cy.loginAs("admin");
		cy.intercept("GET", LIST_URL).as("listStockEntries");
		cy.visitApp("/stock/stock-entries");
		cy.wait("@listStockEntries");
		cy.dt("desk-list").should("exist");
	});

	it("loads without an 'Invalid filters' error, and the GET carries no unset params", () => {
		cy.contains(/Invalid filters/i).should("not.exist");
		cy.contains("Could not load stock entries").should("not.exist");
		expectCleanRequests();
	});

	it("shows rows", function () {
		countStockEntries({}).then((n) => {
			if (!n) this.skip(); // no Stock Entry on this site
			cy.dt("desk-list").find("[data-test-row]").should("have.length.gte", 1);
		});
	});

	it("the purpose filter narrows the rows", function () {
		// A purpose with rows, so the narrowed list is not empty by accident.
		const counts = {};
		cy.wrap(PURPOSES)
			.each((purpose) =>
				countStockEntries({ purpose }).then((n) => {
					counts[purpose] = n;
				})
			)
			.then(() => {
				const purpose = PURPOSES.find((p) => counts[p] > 0);
				if (!purpose) this.skip();
				const others = PURPOSES.filter((p) => p !== purpose);

				cy.intercept({ method: "GET", url: LIST_URL, query: { purpose } }).as("byPurpose");
				cy.get('select[aria-label="Purpose"]').select(purpose);
				cy.location("search").should("include", "purpose=");
				cy.wait("@byPurpose").then(({ request, response }) => {
					expect(request.url, "no unset param").not.to.include("=undefined");
					expect(response.statusCode).to.eq(200);
					const rows = response.body.message.rows || [];
					rows.forEach((r) => expect(r.purpose, "server row purpose").to.eq(purpose));
				});

				cy.dt("desk-list")
					.find("[data-test-row]")
					.should("have.length.gte", 1)
					.each(($row) => {
						expect($row.text(), "row purpose").to.include(purpose);
						others.forEach((o) => expect($row.text()).not.to.include(o));
					});
				cy.contains(/Invalid filters/i).should("not.exist");
				expectCleanRequests();
			});
	});
});

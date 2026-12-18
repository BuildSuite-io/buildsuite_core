// The Subcontractor Bill detail's editors and actions:
// - typing in the billing panel does not re-run the pickers' option queries.

describe("Subcontractor Bill detail — editors and actions", () => {
	let draft;

	before(() => {
		cy.loginAs("admin");
		cy.request("/api/method/buildsuite_core.api.cypress_setup.ensure_cypress_bills").then(
			(res) => {
				draft = res.body.message.draft;
			}
		);
	});

	it("typing a retention % does not re-query the tax-template or expense-account pickers", function () {
		if (!draft) this.skip();
		cy.loginAs("admin");
		let pickerQueries = 0;
		cy.intercept("POST", "**/api/method/frappe.client.get_list", (req) => {
			const doctype = req.body && req.body.doctype;
			if (doctype === "Purchase Taxes and Charges Template" || doctype === "Account")
				pickerQueries++;
		});
		cy.visitApp(`/subcontractor-bills/${draft}`);
		cy.contains("label", "Retention %").should("be.visible");
		cy.wait(1500); // the pickers' first load
		cy.then(() => {
			pickerQueries = 0;
		});
		cy.contains("label", "Retention %").parent().find("input").clear().type("7.5");
		cy.wait(1500);
		cy.then(() => expect(pickerQueries).to.eq(0));
	});
});

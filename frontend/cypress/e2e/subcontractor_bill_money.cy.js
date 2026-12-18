// A Subcontractor Bill's money is permission level 1 (client decision, 2026-12-18): the Site
// Engineer reads a bill's quantities, dates and status, never its rates, amounts, taxes or totals,
// and a work order page shows them no Billed to date / Retention held. An admin still sees them.
// The bill and work order come from cypress_setup.ensure_cypress_site_engineer_bill (the Site
// Engineer is put on the work order's project team); the spec skips when the site has no such bill.

const API = "/api/method/buildsuite_core.api.subcontractor_bill";

describe("Subcontractor Bill money: hidden from the Site Engineer", () => {
	let bill; // a work-order bill the Site Engineer reads
	let workOrder;

	before(() => {
		// A work-order bill, with the Cypress Site Engineer on that work order's project team.
		cy.loginAs("admin");
		cy.request(
			"/api/method/buildsuite_core.api.cypress_setup.ensure_cypress_site_engineer_bill"
		).then((res) => {
			bill = res.body.message.bill;
			workOrder = res.body.message.work_order;
		});
		cy.loginAs("site-engineer");
		cy.request(`${API}.list_bills`).then((res) => {
			// The list sends the amounts as null, keys kept.
			(res.body.message || []).forEach((r) => {
				expect(r).to.have.property("gross", null);
				expect(r).to.have.property("net_payable", null);
			});
		});
		cy.then(() => {
			if (!bill) return;
			cy.request(`${API}.get_bill?name=${encodeURIComponent(bill)}`).then((r) => {
				const doc = r.body.message;
				expect(doc.gross).to.equal(null);
				(doc.lines || []).forEach((l) => {
					expect(l.rate).to.equal(null);
					expect(l.this_period_amount).to.equal(null);
				});
			});
		});
	});

	it("bill list: no Gross, Retention or Net payable columns", function () {
		if (!bill) this.skip();
		cy.loginAs("site-engineer");
		cy.visitApp("/subcontractor-bills");
		cy.contains(bill).should("exist");
		cy.contains("th", "Bill ID").should("exist");
		["Gross", "Retention", "Net payable"].forEach((h) =>
			cy.contains("th", h).should("not.exist")
		);
	});

	it("bill page: quantities only, no rates, amounts, taxes or billing panel", function () {
		if (!bill) this.skip();
		cy.loginAs("site-engineer");
		cy.visitApp(`/subcontractor-bills/${bill}`);
		cy.dt("page-title").should("be.visible");
		cy.contains("Lines — claimed against schedule of values").should("be.visible");
		cy.contains("th", "This period qty").should("exist");
		cy.contains("th", "This period amount").should("not.exist");
		cy.contains("th", /^Rate$/).should("not.exist");
		cy.contains("Gross this period").should("not.exist");
		cy.contains("Gross bill value").should("not.exist");
		cy.contains("Net payable").should("not.exist");
		cy.contains("h3", "Taxes and Charges").should("not.exist");
		cy.contains("Retention, TDS & discount").should("not.exist");
		cy.contains("button", "Make Payment").should("not.exist");
	});

	it("work order page: no Billed to date, Retention held or bill amounts", function () {
		if (!workOrder) this.skip();
		cy.loginAs("site-engineer");
		cy.visitApp(`/subcontractor-work-orders/${encodeURIComponent(workOrder)}`);
		cy.dt("page-title").should("be.visible");
		cy.contains("Billed to date").should("not.exist");
		cy.contains("Retention held").should("not.exist");
		cy.contains("Total value").should("not.exist");
	});

	it("an admin still sees the bill's money", function () {
		if (!bill) this.skip();
		cy.loginAs("admin");
		cy.visitApp(`/subcontractor-bills/${bill}`);
		cy.contains("Gross this period").should("be.visible");
		cy.contains("th", "This period amount").should("exist");
		cy.contains("h3", "Taxes and Charges").should("exist");
	});
});

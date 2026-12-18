// BOQ "Committed" on item rows (PR #575, merged into develop).
//
// A Purchase Order line coded to a BOQ item (A.5) counts in its group's Committed AND on the item
// row; a line coded to the group alone counts only on the group. Clicking the item's figure opens
// the drill-down with that item's lines only.
//
// Fixture (idempotent, its own project "Cypress BOQ Committed"):
//   buildsuite_core.api.cypress_setup.ensure_cypress_boq_committed
//   -> an approved BOQ with group A and item A.5, and ONE submitted PO with a line coded to item
//      A.5 and a line coded to group A only. The spec assumes no other submitted order on that
//      project is coded to group A (the fixture never makes a second one).
// Persona users: buildsuite_core.api.cypress_setup.ensure_cypress_users
//
// Selectors: data-test="boq-group-committed" / "boq-item-committed" carry data-code and
// data-amount (the raw figure; the cell shows it compacted), "boq-committed-drill" and
// "boq-committed-drill-row" (frontend/src/views/BoqDetailView.vue).

const api = (method) => `/api/method/${method}`;

describe("BOQ: Committed on item rows", () => {
	let fx;

	before(() => {
		cy.loginAs("admin");
		cy.request(api("buildsuite_core.api.cypress_setup.ensure_cypress_boq_committed")).then(
			(res) => {
				fx = res.body.message;
			}
		);
	});

	beforeEach(function () {
		if (!fx) this.skip(); // couldn't provision the BOQ + order on this site
		cy.loginAs("admin");
		cy.visitApp(`/boq/${encodeURIComponent(fx.boq)}`);
		cy.get(`[data-test="boq-group-committed"][data-code="${fx.group_code}"]`).should("exist");
		// Groups start collapsed: open group A so its item rows render.
		cy.get(`[data-test="boq-group-toggle"][data-code="${fx.group_code}"]`).then(($t) => {
			if ($t.attr("aria-expanded") !== "true") cy.wrap($t).click();
		});
		cy.get(`[data-test="boq-item-committed"][data-code="${fx.item_code}"]`).should("exist");
	});

	it("the group counts both lines; the item counts only its own", () => {
		const itemAmount = Number(fx.item_line.amount);
		const groupAmount = itemAmount + Number(fx.group_line.amount);

		// The figures load after the tree: retry until they land.
		cy.get(`[data-test="boq-group-committed"][data-code="${fx.group_code}"]`).should(($c) =>
			expect(Number($c.attr("data-amount")), "group Committed").to.eq(groupAmount)
		);
		cy.get(`[data-test="boq-item-committed"][data-code="${fx.item_code}"]`).should(($c) =>
			expect(Number($c.attr("data-amount")), "item Committed").to.eq(itemAmount)
		);
		// The item figure is a link to its drill-down (it shows only when there is something).
		cy.get(`[data-test="boq-item-committed"][data-code="${fx.item_code}"]`)
			.find("button")
			.should("be.visible");
	});

	it("the item's drill-down lists only the line coded to it", () => {
		cy.get(`[data-test="boq-item-committed"][data-code="${fx.item_code}"]`)
			.find("button")
			.click();
		cy.dt("boq-committed-drill").within(() => {
			cy.contains("h2", fx.item_code).should("be.visible");
			cy.dt("boq-committed-drill-row").should("have.length", 1);
			cy.dt("boq-committed-drill-row")
				.first()
				.should("contain", fx.purchase_order)
				.and("contain", fx.item_line.item_name)
				.and("not.contain", fx.group_line.item_name);
		});
	});

	it("the group's drill-down still lists both lines", () => {
		cy.get(`[data-test="boq-group-committed"][data-code="${fx.group_code}"]`)
			.find("button")
			.click();
		cy.dt("boq-committed-drill").within(() => {
			cy.dt("boq-committed-drill-row").should("have.length", 2);
			cy.contains('[data-test="boq-committed-drill-row"]', fx.item_line.item_name).should(
				"exist"
			);
			cy.contains('[data-test="boq-committed-drill-row"]', fx.group_line.item_name).should(
				"exist"
			);
		});
	});
});

// Customers is one page with one header, under Sales and under Project Finance alike: the panel
// renders its own page and takes the trail of the workspace it is opened from.

describe("Customers: one page header", () => {
	beforeEach(() => {
		cy.viewport(1366, 900);
		cy.login();
	});

	it("under Sales", () => {
		cy.visitApp("/customers");
		cy.dt("page-title").should("have.length", 1).and("contain", "Customers");
		// the page's trail, not the side panel (which lists every workspace)
		cy.dt("page-title")
			.closest(".desk-page")
			.children("nav")
			.should("contain", "Sales")
			.and("not.contain", "Project Finance");
	});

	it("under Project Finance", () => {
		cy.visitApp("/project-finance/customers");
		cy.dt("page-title").should("have.length", 1).and("contain", "Customers");
		cy.dt("page-title")
			.closest(".desk-page")
			.children("nav")
			.should("contain", "Project Finance");
	});
});

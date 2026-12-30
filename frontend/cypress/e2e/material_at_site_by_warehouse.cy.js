// Material at site: show stock by Project (the default) or by Warehouse, as in the prototype.
// By warehouse swaps the Project picker for a Warehouse picker, keeps the choice in the address
// (?by=warehouse) and reads buildsuite_core.api.procurement_report.site_stock_by_warehouse.

describe("Material at site: Project or Warehouse", () => {
	beforeEach(() => {
		cy.viewport(1366, 900);
		cy.login();
	});

	it("starts by project, and the switch moves it to warehouses and back", () => {
		cy.intercept("**/*procurement_report.site_stock_by_warehouse*").as("byWarehouse");
		cy.visitApp("/procurement/report/site-stock");
		cy.get('[data-stock-by-opt="project"]').should("have.attr", "aria-pressed", "true");
		cy.dt("stock-warehouse").should("not.exist");
		cy.contains("label", "Project").should("exist");

		cy.get('[data-stock-by-opt="warehouse"]').click();
		cy.wait("@byWarehouse").its("response.statusCode").should("eq", 200);
		cy.location("search").should("contain", "by=warehouse");
		cy.get('[data-stock-by-opt="warehouse"]').should("have.attr", "aria-pressed", "true");
		cy.dt("stock-warehouse").should("be.visible");
		cy.screenshot("material-at-site-by-warehouse", { capture: "viewport" });

		cy.get('[data-stock-by-opt="project"]').click();
		cy.location("search").should("not.contain", "by=warehouse");
		cy.dt("stock-warehouse").should("not.exist");
	});
});

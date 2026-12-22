// Project Scope Settings (Desk): an administrator sees the shipped Subcontractor Bill rule, the
// document types scoped in code with why each is built in, and a Document Type picker that offers
// only document types a rule can scope.

const SEARCH =
	"/api/method/buildsuite_core.buildsuite_core.doctype.project_scope_settings.project_scope_settings.search_doctypes";

describe("Project Scope Settings", () => {
	beforeEach(() => cy.login());

	it("shows the standard Subcontractor Bill rule and the built-in document types", () => {
		cy.visit("/app/project-scope-settings");
		cy.get('[data-fieldname="rules"]').should("contain", "Subcontractor Bill");
		cy.get('[data-fieldname="built_in_html"]')
			.should("contain", "Subcontractor Work Order")
			.and("contain", "other scoping passes through it")
			.and("contain", "Purchase Order");
	});

	it("the picker offers Measurement Book, not a built-in or hooked document type", () => {
		cy.request({
			url: SEARCH,
			qs: {
				doctype: "DocType",
				txt: "",
				searchfield: "name",
				start: 0,
				page_len: 500,
				filters: "{}",
			},
		}).then(({ body }) => {
			const names = body.message.map((r) => r[0]);
			expect(names).to.include("Measurement Book");
			expect(names).not.to.include("Subcontractor Work Order");
			expect(names).not.to.include("Subcontractor Bill");
			expect(names).not.to.include("Task");
		});
	});
});

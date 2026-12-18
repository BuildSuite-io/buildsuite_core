// New project: the Client "+ New" (create a customer inline) needs Customer create (depends on
// fix/permission-gaps, not yet merged into develop: NewProjectView.vue gates the button on
// canCreate('customer'), and api.customers.create_customer now refuses without Customer create,
// where Project create alone used to be enough).
//
//   A user with Project create but no Customer create: no "+ New" beside the Client picker, and the
//     server refuses create_customer.
//   The PM (creates both): sees "+ New".
//
// No shipped persona creates projects without customers, so the first case uses its own
// test-only persona.
//
// Fixtures (idempotent):
//   buildsuite_core.api.cypress_setup.ensure_cypress_project_creator
//     -> role / persona "Cypress Project Creator" (Project read+write+create; read on Customer,
//        Company, Project Type, Project Category) and its user cypress-project-creator@buildsuite.test
//   buildsuite_core.api.cypress_setup.ensure_cypress_users (the PM)

const api = (method) => `/api/method/${method}`;
const CREATOR = "cypress-project-creator@buildsuite.test";

// The Client field on the new-project form (DeskField: its label, then the picker and the button).
const clientField = () => cy.contains("label", /^\s*Client\s*\*?\s*$/).parent();

function openNewProject() {
	cy.visitApp("/projects/new");
	cy.dt("page-title").should("contain", "New Project");
	cy.dt("pick-customer").should("be.visible"); // the form (not the no-permission note) rendered
}

describe("New project: '+ New' customer follows Customer create", () => {
	before(() => {
		// Grants DocPerms to its test role, so the caller needs System Manager (the admin persona
		// has it). Or run it once: bench --site <site> execute
		//   buildsuite_core.api.cypress_setup.ensure_cypress_project_creator
		cy.loginAs("admin");
		cy.request(api("buildsuite_core.api.cypress_setup.ensure_cypress_project_creator"))
			.its("body.message.user")
			.should("eq", CREATOR);
	});

	it("a user who may create projects but not customers sees no '+ New'", () => {
		cy.login(CREATOR, Cypress.config("adminPassword"));
		cy.request(api("buildsuite_core.api.permission.get_resource_permissions")).then(
			({ body }) => {
				expect(body.message.project?.c, "Project create").to.equal(true);
				expect(body.message.customer?.c, "Customer create").not.to.equal(true);
			}
		);

		openNewProject();
		clientField().within(() => {
			cy.contains("button", "+ New").should("not.exist");
		});
	});

	it("the server refuses that user a customer, too", () => {
		cy.login(CREATOR, Cypress.config("adminPassword"));
		cy.visitApp("/projects/new");
		cy.window()
			.its("csrf_token")
			.then((token) =>
				cy.request({
					method: "POST",
					url: api("buildsuite_core.api.customers.create_customer"),
					headers: { "X-Frappe-CSRF-Token": token },
					body: { customer_name: `Cypress refused customer ${Date.now()}` },
					failOnStatusCode: false,
				})
			)
			.its("status")
			.should("eq", 403);
	});

	it("the PM sees '+ New' beside the Client picker", () => {
		cy.loginAs("pm");
		openNewProject();
		clientField().within(() => {
			cy.contains("button", "+ New").should("be.visible");
		});
	});
});

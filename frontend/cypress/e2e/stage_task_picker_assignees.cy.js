// The New Stage Planning wizard's task picker: its assignee filter offers the people the project's
// tasks belong to, not a fixed list of demo users. Creates its own project (as admin) and a task
// (as the PM, so the PM is the task's assignee) over the REST API and deletes them afterwards.

const PM = "cypress-pm@buildsuite.test";
const created = [];

function withCsrf(fn) {
	cy.visitApp("/");
	return cy
		.window()
		.its("csrf_token", { timeout: 60000 })
		.then((token) => fn(token));
}

function insert(token, doctype, doc) {
	return cy
		.request({
			method: "POST",
			url: `/api/resource/${encodeURIComponent(doctype)}`,
			headers: { "X-Frappe-CSRF-Token": token },
			body: doc,
		})
		.its("body.data.name")
		.then((name) => {
			created.unshift({ doctype, name });
			return name;
		});
}

describe("Stage task picker: assignee filter", () => {
	after(() => {
		cy.login();
		withCsrf((token) =>
			created.forEach(({ doctype, name }) =>
				cy.request({
					method: "DELETE",
					url: `/api/resource/${encodeURIComponent(doctype)}/${encodeURIComponent(
						name
					)}`,
					headers: { "X-Frappe-CSRF-Token": token },
					failOnStatusCode: false,
				})
			)
		);
	});

	it("lists the project's task assignees", () => {
		cy.login();
		withCsrf((token) =>
			insert(token, "Project", {
				project_name: `Cypress Stage Picker ${Date.now()}`,
				project_manager: PM,
				is_group: 1,
			})
		).then((project) => {
			cy.loginAs("pm");
			withCsrf((token) =>
				insert(token, "Task", {
					subject: "Cypress picker task",
					project,
					type: "Activity",
				})
			);

			cy.visitApp(`/stage-plannings/new?projectId=${encodeURIComponent(project)}`);
			cy.dt("field-stage-name").type("Cypress picker stage");
			cy.contains("button", /Next/i).click();

			// The task has no work package: it is listed (collapsed) under "Unassigned".
			cy.contains("Unassigned", { timeout: 30000 }).should("be.visible");
			cy.contains("option", "— Any assignee —")
				.parent("select")
				.find("option")
				.then((options) => {
					const values = [...options].map((o) => o.value).filter(Boolean);
					expect(values).to.deep.equal([PM]);
				});
		});
	});
});

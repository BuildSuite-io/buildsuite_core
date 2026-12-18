// New Work Package opened from a project (?projectId=): the page names that project in its
// subtitle and breadcrumb, read from the backend.

describe("New Work Package: parent project", () => {
	beforeEach(() => cy.login());

	it("names the project it is created under", () => {
		cy.request({
			url: "/api/method/frappe.client.get_list",
			qs: {
				doctype: "Project",
				fields: JSON.stringify(["name", "project_name"]),
				limit_page_length: 1,
			},
		})
			.its("body.message.0")
			.then((project) => {
				cy.visitApp(`/work-packages/new?projectId=${encodeURIComponent(project.name)}`);
				cy.contains(`Under ${project.project_name}`, { timeout: 30000 }).should(
					"be.visible"
				);
				cy.get(`a[href$="/projects/${encodeURIComponent(project.name)}"]`).should(
					"contain",
					project.project_name
				);
			});
	});
});

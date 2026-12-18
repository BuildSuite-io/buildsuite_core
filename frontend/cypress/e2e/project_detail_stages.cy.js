// The project page's Stage Planning tab: who is offered the template seed, what a refused seed
// says, and the stage status read against the local date.
//
// Needs the Commercial Project Template (as template_seed.cy.js does).

const SEED = "**/buildsuite_core.utils.project.seed_stages_from_template";
const SITE_ENGINEER = "cypress-site-engineer@buildsuite.test";

function withToken(fn) {
	cy.window()
		.its("csrf_token")
		.then((token) => fn({ "X-Frappe-CSRF-Token": token }));
}

function asAdmin(fn) {
	cy.login();
	cy.visitApp("/projects");
	withToken(fn);
}

describe("Project page: Stage Planning tab", () => {
	let project;

	before(() => {
		asAdmin((headers) =>
			cy
				.request({
					method: "POST",
					url: "/api/resource/Project",
					headers,
					body: {
						project_name: `ProjectDetail Stages ${Date.now()}`,
						project_category: "Commercial",
						expected_start_date: "2026-01-05",
						expected_end_date: "2027-12-31",
					},
				})
				.its("body.data.name")
				.then((name) => {
					project = name;
					cy.request({
						method: "POST",
						url: "/api/method/buildsuite_core.api.project_team.add_project_team_member",
						headers,
						body: { project: name, user: SITE_ENGINEER },
					});
					cy.request({
						method: "POST",
						url: "/api/method/buildsuite_core.api.project_settings.set_project_tab_overrides",
						headers,
						body: {
							project: name,
							overrides: JSON.stringify({ "stage-planning": true }),
						},
					});
				})
		);
	});

	after(() => {
		if (!project) return;
		asAdmin((headers) => {
			cy.request({
				url: "/api/method/frappe.client.get_list",
				qs: {
					doctype: "Stage Planning",
					filters: JSON.stringify([["project", "=", project]]),
					fields: JSON.stringify(["name"]),
					limit_page_length: 0,
				},
			}).then((res) => {
				(res.body.message || []).forEach((s) =>
					cy.request({
						method: "DELETE",
						url: `/api/resource/Stage Planning/${encodeURIComponent(s.name)}`,
						headers,
						failOnStatusCode: false,
					})
				);
			});
			cy.request({
				method: "DELETE",
				url: `/api/resource/Project/${encodeURIComponent(project)}`,
				headers,
				failOnStatusCode: false,
			});
		});
	});

	const openStages = () => {
		cy.visitApp(`/projects/${encodeURIComponent(project)}#stage-planning`);
		cy.contains("No stages planned yet.", { timeout: 30000 }).should("be.visible");
	};

	it("a user who cannot edit the project is not offered the template seed", () => {
		// The seed writes to the project (the server checks Project write); a Site Engineer may
		// plan stages but not edit the project, so only the manual path is offered.
		cy.login(SITE_ENGINEER);
		openStages();
		cy.contains("button", /Seed from/).should("not.exist");
		cy.contains("No template configured").should("not.exist");
		cy.contains("a", "Plan first stage").should("be.visible");
	});

	it("a refused seed shows the server's message, not the exception class", () => {
		cy.login();
		cy.intercept("POST", SEED, {
			statusCode: 417,
			body: {
				exception: "frappe.exceptions.ValidationError: No template is configured",
				exc_type: "ValidationError",
				_server_messages: JSON.stringify([
					JSON.stringify({
						message: "No template is configured for category Commercial.",
					}),
				]),
			},
		}).as("seed");
		openStages();
		cy.contains("button", /Seed from Commercial template/).click();
		cy.confirmAccept();
		cy.wait("@seed", { timeout: 30000 });
		cy.contains("No template is configured for category Commercial.").should("be.visible");
		cy.contains("frappe.exceptions").should("not.exist");
	});

	it("a stage's status reads the local date", () => {
		// Half an hour after local midnight on the stage's first day it is In Progress. The UTC date
		// is still the day before east of UTC, which read it as Not Started.
		asAdmin((headers) =>
			cy.request({
				method: "POST",
				url: "/api/resource/Stage Planning",
				headers,
				body: {
					project,
					stage_name: "ProjectDetail local date",
					planned_start: "2026-06-10",
					planned_end: "2026-06-20",
				},
			})
		);
		cy.clock(new Date(2026, 5, 10, 0, 30).getTime(), ["Date"]);
		cy.visitApp(`/projects/${encodeURIComponent(project)}#stage-planning`);
		cy.contains("tr", "ProjectDetail local date", { timeout: 30000 })
			.should("contain.text", "In Progress")
			.and("not.contain.text", "Not Started");
	});
});

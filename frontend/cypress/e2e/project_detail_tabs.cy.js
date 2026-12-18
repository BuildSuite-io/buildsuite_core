// The project page resolves its open tab (from the URL hash) against the tabs it shows. That list
// changes after the first render: the project's own Show / Hide overrides arrive after the page
// draws, and Page tabs can hide the tab that is open. When the open tab is no longer offered, the
// page falls back to Overview instead of keeping a panel open with no tab for it.

const OVERRIDES = "/api/method/buildsuite_core.api.project_settings.set_project_tab_overrides";

function withToken(fn) {
	cy.window()
		.its("csrf_token")
		.then((token) => fn({ "X-Frappe-CSRF-Token": token }));
}

describe("Project page tabs", () => {
	let project;
	const extra = []; // more throwaway projects, deleted children first

	before(() => {
		cy.login();
		cy.visitApp("/projects");
		withToken((headers) =>
			cy
				.request({
					method: "POST",
					url: "/api/resource/Project",
					headers,
					body: { project_name: `ProjectDetail Tabs ${Date.now()}` },
				})
				.its("body.data.name")
				.then((name) => {
					project = name;
				})
		);
	});

	after(() => {
		cy.login();
		cy.visitApp("/projects");
		withToken((headers) =>
			[...extra, project].filter(Boolean).forEach((name) =>
				cy.request({
					method: "DELETE",
					url: `/api/resource/Project/${encodeURIComponent(name)}`,
					headers,
					failOnStatusCode: false,
				})
			)
		);
	});

	const tabButton = (label) => cy.contains("div.border-b.border-ink-200.flex button", label);

	it("a deep link to a tab the project hides opens Overview", () => {
		cy.login();
		cy.visitApp("/projects");
		withToken((headers) =>
			cy.request({
				method: "POST",
				url: OVERRIDES,
				headers,
				body: { project, overrides: JSON.stringify({ tasks: false }) },
			})
		);
		cy.intercept("POST", "**/*get_project_tab_overrides*").as("overrides");
		cy.visitApp(`/projects/${encodeURIComponent(project)}#tasks`);
		cy.wait("@overrides", { timeout: 30000 });
		tabButton("Overview").should("have.class", "text-brand-600");
		tabButton("Tasks").should("not.exist");
		cy.get('input[placeholder="Search tasks…"]').should("not.exist");
	});

	it("hiding the open tab in Page tabs returns to Overview", () => {
		cy.login();
		cy.visitApp("/projects");
		withToken((headers) =>
			cy.request({
				method: "POST",
				url: OVERRIDES,
				headers,
				body: { project, overrides: JSON.stringify({ tasks: true }) },
			})
		);
		cy.intercept("POST", "**/*get_project_tab_overrides*").as("overrides");
		cy.visitApp(`/projects/${encodeURIComponent(project)}#tasks`);
		cy.wait("@overrides", { timeout: 30000 });
		tabButton("Tasks").should("have.class", "text-brand-600");
		cy.get('input[placeholder="Search tasks…"]').should("be.visible");

		cy.get('button[aria-haspopup="menu"]').click();
		cy.contains('[role="menu"] button', "Page tabs").click();
		cy.contains(".fixed.inset-0 .text-sm.text-ink-900", "Tasks")
			.parents(".flex.items-center.gap-3")
			.contains("button", "Hide")
			.click();
		cy.contains(".fixed.inset-0 footer button", "Save").click();

		tabButton("Tasks").should("not.exist");
		tabButton("Overview").should("have.class", "text-brand-600");
		cy.get('input[placeholder="Search tasks…"]').should("not.exist");
	});
});

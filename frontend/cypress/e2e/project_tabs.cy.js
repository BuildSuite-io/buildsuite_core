// The Project page: tabs an installed app adds with sdk.project.addTab (SDK 1.14).
//
// No extension app is needed: the test serves the page a tiny extension module (a data: URL) as
// the site's only frontend extension, before the app boots. It adds a "Budget" tab placed between
// Work Packages (30) and Tasks (40), a tab that ties with Tasks, one with no order (after every
// Core tab), one its `when` hides, and tries to take Core's "tasks" id.

import { appUrl } from "../../src/utils/appRoute";
import { PROJECT_TAB_IDS } from "../../src/data/projectTabs";

const OVERRIDES = "/api/method/buildsuite_core.api.project_settings.set_project_tab_overrides";

const EXTENSION = `
export default function register(sdk) {
	const { h } = sdk.vue;
	const probe = (test) => ({
		props: ["project", "projectId"],
		setup(p) {
			return () =>
				h(
					"div",
					{
						"data-test": test,
						"data-project-id": p.projectId,
						"data-project-name": p.project ? p.project.name : "",
					},
					test
				);
		},
	});
	sdk.project.addTab({
		id: "cy-budget",
		label: "Budget",
		component: probe("cy-budget-tab"),
		order: 35,
		count: (ctx) => (ctx.project && ctx.projectId ? 7 : null),
	});
	sdk.project.addTab({ id: "cy-tie", label: "Tie", component: probe("cy-tie-tab"), order: 40 });
	sdk.project.addTab({ id: "cy-closure", label: "Closure", component: probe("cy-closure-tab") });
	sdk.project.addTab({
		id: "cy-hidden",
		label: "Hidden",
		component: probe("cy-hidden-tab"),
		when: () => false,
	});
	sdk.project.addTab({ id: "tasks", label: "Hijack", component: probe("cy-hijack-tab") });
}
`;

// Pin window.buildsuite_extensions to the probe before the page's boot script (or the dev boot)
// assigns the site's own list; watch console.warn for the refusal.
function withProbeExtension(win) {
	const list = [
		{
			name: "cy_project_tabs",
			js: `data:text/javascript;charset=utf-8,${encodeURIComponent(EXTENSION)}`,
		},
	];
	Object.defineProperty(win, "buildsuite_extensions", {
		configurable: true,
		get: () => list,
		set: () => {},
	});
	cy.spy(win.console, "warn").as("warn");
}

function withToken(fn) {
	cy.window()
		.its("csrf_token")
		.then((token) => fn({ "X-Frappe-CSRF-Token": token }));
}

const TAB_BAR = "div.border-b.border-ink-200.flex.overflow-x-auto > button";
const tabButton = (label, opts) => cy.contains(TAB_BAR, label, opts);
// The tab labels in page order, without their "(N)" counts.
const tabLabels = () =>
	cy.get(TAB_BAR).then(($els) => [...$els].map((el) => el.firstChild.textContent.trim()));

describe("Project page: tabs from installed apps", () => {
	let project;
	const projectName = `ProjectTabs SDK ${Date.now()}`;

	before(() => {
		cy.loginAs("admin");
		cy.visitApp("/projects");
		withToken((headers) =>
			cy
				.request({
					method: "POST",
					url: "/api/resource/Project",
					headers,
					body: { project_name: projectName },
				})
				.its("body.data.name")
				.then((name) => {
					project = name;
					// Show every Core tab on this project, whatever the site's template hides.
					cy.request({
						method: "POST",
						url: OVERRIDES,
						headers,
						body: {
							project,
							overrides: JSON.stringify(
								Object.fromEntries(PROJECT_TAB_IDS.map((id) => [id, true]))
							),
						},
					});
				})
		);
	});

	after(() => {
		cy.loginAs("admin");
		cy.visitApp("/projects");
		withToken((headers) =>
			cy.request({
				method: "DELETE",
				url: `/api/resource/Project/${encodeURIComponent(project)}`,
				headers,
				failOnStatusCode: false,
			})
		);
	});

	const open = (hash = "") =>
		cy.visit(appUrl(`/projects/${encodeURIComponent(project)}${hash}`), {
			onBeforeLoad: withProbeExtension,
		});

	it("places the app's tabs by order, with their counts, and renders the open one", () => {
		cy.loginAs("admin");
		open();
		tabButton("Budget", { timeout: 30000 }).should("contain", "(7)");
		tabButton("Work Packages").should("exist"); // the project's overrides have loaded
		tabLabels().then((labels) => {
			const at = (l) => labels.indexOf(l);
			expect(at("Budget")).to.equal(at("Work Packages") + 1);
			expect(at("Tasks")).to.equal(at("Budget") + 1);
			expect(at("Tie")).to.equal(at("Tasks") + 1); // a tie goes after Core's tab
			expect(labels[labels.length - 1]).to.equal("Closure"); // no order: after Core's
			expect(labels).not.to.include("Hidden"); // its when() is false
			expect(labels).not.to.include("Hijack"); // Core's id is refused
		});
		cy.get("@warn").should("be.calledWithMatch", /cannot add a Project tab "tasks"/);

		tabButton("Budget").click();
		cy.location("hash").should("eq", "#cy-budget");
		tabButton("Budget").should("have.class", "text-brand-600");
		cy.dt("cy-budget-tab")
			.should("have.attr", "data-project-id", project)
			.and("have.attr", "data-project-name", projectName);

		// Core's Tasks tab still opens its own panel, and the app's panel goes.
		tabButton("Tasks").click();
		cy.get('input[placeholder="Search tasks…"]').should("exist");
		cy.dt("cy-budget-tab").should("not.exist");
	});

	it("opens an app's tab from the hash deep link", () => {
		cy.loginAs("admin");
		open("#cy-closure");
		cy.dt("cy-closure-tab", { timeout: 30000 }).should(
			"have.attr",
			"data-project-id",
			project
		);
		tabButton("Closure").should("have.class", "text-brand-600");
	});

	it("a deep link to a tab whose when() is false opens Overview", () => {
		cy.loginAs("admin");
		open("#cy-hidden");
		tabButton("Budget", { timeout: 30000 }).should("exist");
		tabButton("Overview").should("have.class", "text-brand-600");
		cy.dt("cy-hidden-tab").should("not.exist");
	});

	it("adds nothing without an extension", () => {
		cy.loginAs("admin");
		cy.visitApp(`/projects/${encodeURIComponent(project)}`);
		tabButton("Overview", { timeout: 30000 }).should("exist");
		cy.get(TAB_BAR).should("not.contain", "Budget").and("not.contain", "Closure");
		cy.get('[data-test^="cy-"]').should("not.exist");
	});
});

// PM and QS off the profit and loss; QS gets the Stock workspace (PR #577, merged into develop).
//
//   PM:       no Profit & Loss tile on the Project Finance workspace, no "Project P&L" tile on a
//             project's Overview, and a deep link to /project-finance/report/pnl is sent away.
//   QS:       the same as the PM, plus the Stock workspace in the sidebar and Material at Site
//             opens.
//   Director: still sees both P&L tiles (the positive control).
//
// Fixtures: the persona users only (buildsuite_core.api.cypress_setup.ensure_cypress_users), the
// shipped report anchors and workspace roles (the pm_qs_finance_reports_qs_stock patch on an
// existing site), and any one project the persona can read (the spec skips if it reads none).

import { appUrl } from "../../src/utils/appRoute";

const api = (method) => `/api/method/${method}`;
const PNL_ROUTE = "/project-finance/report/pnl";
const pnlLink = `a[href*="${PNL_ROUTE}"]`;

// The router sends a refused report link to the app's root, which opens Home.
function expectBouncedHome() {
	cy.location("pathname").should("match", new RegExp(`^${appUrl("")}(/home)?/?$`));
}

// The first project this persona can read, or null.
function readableProject() {
	return cy
		.request(
			`${api("frappe.client.get_list")}?doctype=Project&fields=${encodeURIComponent(
				'["name"]'
			)}&limit_page_length=1`
		)
		.then(({ body }) => body.message?.[0]?.name || null);
}

function openProjectOverview(project) {
	cy.visitApp(`/projects/${encodeURIComponent(project)}`);
	cy.dt("page-title").should("be.visible");
	// The Overview's Reports card (the default tab) has rendered its tiles.
	cy.contains("h3", "Reports").should("be.visible");
}

function expectNoProfitAndLoss() {
	it("has no Profit & Loss tile on the Project Finance workspace", () => {
		cy.intercept("**/api/method/*get_workspace_reports*").as("workspaceReports");
		cy.request(api("buildsuite_core.api.permission.get_access_context")).then(({ body }) => {
			const routes = body.message.report_routes || [];
			expect(routes, "report routes").not.to.include(PNL_ROUTE);
			cy.visitApp("/project-finance");
			cy.location("pathname").should("eq", appUrl("/project-finance"));
			// The Reports group mounts (and loads its tiles) only for someone with a Project
			// Finance report; wait for those tiles before checking one is missing.
			if (routes.some((r) => r.startsWith("/project-finance/report/"))) {
				cy.wait("@workspaceReports");
				cy.get('a[href*="/project-finance/report/"]').should("exist");
			}
			cy.get(pnlLink).should("not.exist");
		});
	});

	it("has no Project P&L tile on a project's Overview", function () {
		readableProject().then((project) => {
			if (!project) this.skip();
			openProjectOverview(project);
			cy.contains("Project P&L").should("not.exist");
			cy.get(pnlLink).should("not.exist");
		});
	});

	it("is sent away from a deep link to the P&L report", () => {
		cy.visitApp(PNL_ROUTE);
		expectBouncedHome();
	});
}

describe("Project Manager: no profit and loss", () => {
	beforeEach(() => cy.loginAs("pm"));
	expectNoProfitAndLoss();
});

describe("Quantity Surveyor: no profit and loss, but Stock", () => {
	beforeEach(() => cy.loginAs("qs"));
	expectNoProfitAndLoss();

	it("sees the Stock workspace in the sidebar", () => {
		cy.request(api("buildsuite_core.api.workspace_setting.get_visible_workspaces")).then(
			({ body }) => {
				expect(body.message.map((w) => w.slug)).to.include("stock");
			}
		);
		cy.visitApp("/home");
		cy.dt("nav-group-workspaces").should("exist");
		// The Workspaces group starts collapsed (its items aren't rendered): open it first.
		cy.get("body").then(($body) => {
			const $toggle = $body.find('[data-test="nav-group-toggle-workspaces"]');
			if ($toggle.attr("aria-expanded") === "false") cy.wrap($toggle).click();
		});
		cy.dt("nav-item-stock").should("be.visible").click();
		cy.location("pathname").should("eq", appUrl("/stock"));
	});

	it("opens Material at Site from the Stock workspace", () => {
		cy.visitApp("/stock");
		cy.get('a[href*="/report/site-stock"]').first().click();
		cy.location("pathname").should("match", /\/report\/site-stock$/);
		cy.dt("page-title").should("be.visible");
	});
});

describe("Director: still sees the profit and loss", () => {
	beforeEach(() => cy.loginAs("director"));

	it("has the Profit & Loss tile on the Project Finance workspace", () => {
		cy.visitApp("/project-finance");
		cy.get(pnlLink).should("exist");
	});

	it("has the Project P&L tile on a project's Overview", function () {
		readableProject().then((project) => {
			if (!project) this.skip();
			openProjectOverview(project);
			cy.contains("a", "Project P&L").should("be.visible");
		});
	});

	it("opens the P&L report", () => {
		cy.visitApp(PNL_ROUTE);
		cy.location("pathname").should("eq", appUrl(PNL_ROUTE));
	});
});

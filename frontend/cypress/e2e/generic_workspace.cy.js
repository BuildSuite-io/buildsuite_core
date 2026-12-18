// The generic workspace page (SDK 1.13): a BuildSuite Workspace record with no page of its own
// (no route, or a route the app has no page for) opens /workspaces/<slug>, which shows the
// record's label and description, its shortcuts and the workspace slots. The side panel lists it.
// A workspace with a page of its own keeps it, and a workspace the user can't see is refused.
//
// The test creates two workspace records (visible to System Manager) and removes them after.

import { appUrl } from "../../src/utils/appRoute";

const STAMP = Date.now().toString(36);
const NO_ROUTE = `cy-generic-${STAMP}`;
const NO_PAGE = `cy-nopage-${STAMP}`;
const LABEL = `Cy Generic ${STAMP}`;
const TILE = `Cy tile ${STAMP}`;

// A probe in workspaces.top, so the page's slots are checked too.
const EXTENSION = `
export default function register(sdk) {
	const { h } = sdk.vue;
	sdk.slots.add("workspaces.top", {
		props: ["workspace", "label"],
		setup(p) {
			return () => h("div", { "data-test": "cy-generic-top", "data-workspace": p.workspace }, p.label);
		},
	});
}
`;
function withProbeExtension(win) {
	const list = [
		{
			name: "cy_generic_workspace",
			js: `data:text/javascript;charset=utf-8,${encodeURIComponent(EXTENSION)}`,
		},
	];
	Object.defineProperty(win, "buildsuite_extensions", {
		configurable: true,
		get: () => list,
		set: () => {},
	});
}

function api(method, url, body) {
	return cy
		.window()
		.its("csrf_token")
		.then((token) =>
			cy.request({
				method,
				url,
				headers: { "X-Frappe-CSRF-Token": token },
				body,
				failOnStatusCode: false,
			})
		);
}

function workspace(slug, label, route) {
	return api("POST", "/api/resource/BuildSuite Workspace", {
		slug,
		label,
		route,
		description: "A workspace an app adds, with no page of its own.",
		sort_order: 900,
		roles: [{ role: "System Manager", access: "full" }],
	}).then((res) => expect(res.status, JSON.stringify(res.body).slice(0, 300)).to.eq(200));
}

describe("Generic workspace page", () => {
	before(() => {
		cy.login();
		cy.visitApp("/home"); // a loaded page, for the CSRF token
		workspace(NO_ROUTE, LABEL, "");
		workspace(NO_PAGE, `${LABEL} B`, `/${NO_PAGE}`);
		api("POST", "/api/method/buildsuite_core.api.workspace_setting.set_workspace_shortcuts", {
			workspace: NO_ROUTE,
			shortcuts: JSON.stringify([
				{ label: TILE, route: "/projects", icon: "clipboard-list" },
			]),
		})
			.its("status")
			.should("eq", 200);
	});

	beforeEach(() => {
		cy.login();
	});

	after(() => {
		cy.login();
		cy.visitApp("/home");
		api("POST", "/api/method/buildsuite_core.api.workspace_setting.set_workspace_shortcuts", {
			workspace: NO_ROUTE,
			shortcuts: "[]",
		});
		api("DELETE", `/api/resource/BuildSuite Workspace/${NO_ROUTE}`);
		api("DELETE", `/api/resource/BuildSuite Workspace/${NO_PAGE}`);
	});

	it("shows the record's label, description, shortcuts and slots", () => {
		cy.visit(appUrl(`/workspaces/${NO_ROUTE}`), { onBeforeLoad: withProbeExtension });
		cy.get('[data-test="generic-workspace-title"]', { timeout: 30000 }).should(
			"contain",
			LABEL
		);
		cy.contains("A workspace an app adds, with no page of its own.");
		cy.dt("workspace-shortcuts").should("contain", TILE);
		cy.dt("cy-generic-top").should("have.attr", "data-workspace", NO_ROUTE);
	});

	it("is listed in the side panel and opens from there", () => {
		cy.visitApp("/home");
		cy.get('[data-test="nav-group-toggle-workspaces"]', { timeout: 30000 }).then(($t) => {
			if ($t.attr("aria-expanded") !== "true") cy.wrap($t).click();
		});
		cy.dt(`nav-item-${NO_ROUTE}`).click();
		cy.location("pathname").should("match", new RegExp(`/workspaces/${NO_ROUTE}$`));
		// A route the app has no page for is listed too, and opens the generic page.
		cy.dt(`nav-item-${NO_PAGE}`).click();
		cy.location("pathname").should("match", new RegExp(`/workspaces/${NO_PAGE}$`));
		cy.dt("generic-workspace-title").should("contain", `${LABEL} B`);
	});

	it("opens the generic page from a workspace route with no page", () => {
		cy.visitApp(`/${NO_PAGE}`);
		cy.location("pathname", { timeout: 30000 }).should(
			"match",
			new RegExp(`/workspaces/${NO_PAGE}$`)
		);
	});

	it("sends a workspace with a page of its own to that page", () => {
		cy.visitApp("/workspaces/procurement");
		cy.location("pathname", { timeout: 30000 }).should("match", /\/procurement$/);
	});

	it("refuses a workspace the user can't see", () => {
		cy.visitApp("/workspaces/no-such-workspace");
		cy.location("pathname", { timeout: 30000 }).should("not.match", /no-such-workspace/);
	});
});

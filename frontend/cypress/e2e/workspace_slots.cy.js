// Workspace pages: the Extension SDK slots workspaces.top, workspace.<slug>.top,
// workspace.<slug>.shortcuts.after and workspace.<slug>.bottom.
//
// No extension app is needed: the test serves the page a tiny extension module (a data: URL) as
// the site's only frontend extension, before the app boots. It fills each slot with a probe that
// writes the props it received into data-* attributes. Without it, the page shows no probe.

import { appUrl } from "../../src/utils/appRoute";

const EXTENSION = `
export default function register(sdk) {
	const { h } = sdk.vue;
	const probe = (test) => ({
		props: ["workspace", "label", "access", "route", "shortcuts"],
		setup(p) {
			return () =>
				h(
					"div",
					{
						"data-test": test,
						"data-workspace": p.workspace,
						"data-label": p.label,
						"data-access": p.access || "",
						"data-route": p.route,
						"data-shortcuts": p.shortcuts ? String(p.shortcuts.length) : "",
					},
					test
				);
		},
	});
	sdk.slots.add("workspaces.top", probe("cy-ws-any-top"));
	for (const slug of ["procurement", "stock"]) {
		sdk.slots.add("workspace." + slug + ".top", probe("cy-ws-top"));
		sdk.slots.add("workspace." + slug + ".shortcuts.after", probe("cy-ws-shortcuts-after"));
		sdk.slots.add("workspace." + slug + ".bottom", probe("cy-ws-bottom"));
	}
}
`;

// Pin window.buildsuite_extensions to the probe before the page's boot script (or the dev boot)
// assigns the site's own list.
function withProbeExtension(win) {
	const list = [
		{
			name: "cy_workspace_slots",
			js: `data:text/javascript;charset=utf-8,${encodeURIComponent(EXTENSION)}`,
		},
	];
	Object.defineProperty(win, "buildsuite_extensions", {
		configurable: true,
		get: () => list,
		set: () => {},
	});
}

describe("Workspace pages: Extension SDK slots", () => {
	beforeEach(() => {
		cy.loginAs("admin");
	});

	it("fills every workspace slot with the workspace's context", () => {
		cy.visit(appUrl("/procurement"), { onBeforeLoad: withProbeExtension });
		cy.get('[data-test="workspace-shortcuts"]', { timeout: 30000 }).should("be.visible");

		cy.dt("cy-ws-any-top")
			.should("have.attr", "data-workspace", "procurement")
			.and("have.attr", "data-label", "Procurement")
			.and("have.attr", "data-access", "full")
			.and("have.attr", "data-route", "/procurement");
		cy.dt("cy-ws-top").should("have.attr", "data-workspace", "procurement");
		cy.dt("cy-ws-bottom").should("have.attr", "data-workspace", "procurement");
		cy.dt("cy-ws-shortcuts-after")
			.should("have.attr", "data-workspace", "procurement")
			.invoke("attr", "data-shortcuts")
			.then((n) => expect(Number(n)).to.be.greaterThan(0));

		// Order on the page: the generic top, the workspace's top, the shortcuts, its after slot,
		// and the bottom slot last.
		cy.get(
			'[data-test="cy-ws-any-top"], [data-test="cy-ws-top"], [data-test="workspace-shortcuts"], [data-test="cy-ws-shortcuts-after"], [data-test="cy-ws-bottom"]'
		).then(($els) => {
			expect([...$els].map((el) => el.dataset.test)).to.deep.equal([
				"cy-ws-any-top",
				"cy-ws-top",
				"workspace-shortcuts",
				"cy-ws-shortcuts-after",
				"cy-ws-bottom",
			]);
		});
	});

	it("passes each page its own workspace, and the generic slot reaches every workspace", () => {
		cy.visit(appUrl("/stock"), { onBeforeLoad: withProbeExtension });
		cy.dt("cy-ws-top").should("have.attr", "data-workspace", "stock");
		cy.dt("cy-ws-bottom").should("have.attr", "data-workspace", "stock");

		// A workspace the probe names no slot for still gets the generic one, and only that.
		cy.visit(appUrl("/estimation"), { onBeforeLoad: withProbeExtension });
		cy.dt("cy-ws-any-top").should("have.attr", "data-workspace", "estimation");
		cy.get('[data-test="workspace-shortcuts"]').should("be.visible");
		cy.get('[data-test="cy-ws-top"]').should("not.exist");
		cy.get('[data-test="cy-ws-bottom"]').should("not.exist");
	});

	it("renders nothing without an extension", () => {
		cy.visitApp("/procurement");
		cy.get('[data-test="workspace-shortcuts"]', { timeout: 30000 }).should("be.visible");
		cy.get('[data-test^="cy-ws-"]').should("not.exist");
	});
});

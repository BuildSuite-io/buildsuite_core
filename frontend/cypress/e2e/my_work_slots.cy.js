// My Work (the home page): the Extension SDK slots my-work.top, my-work.headline.after,
// my-work.lists.after and my-work.side, each given { horizon, persona, homeKind }.
//
// No extension app is needed: the test serves the page a tiny extension module (a data: URL) as
// the site's only frontend extension, before the app boots. Each slot gets a probe that writes the
// props it received into data-* attributes. One more probe, limited with `when` to the Site kind,
// shows that a widget can follow the home kind.

import { appUrl } from "../../src/utils/appRoute";

const SLOTS = ["my-work.top", "my-work.headline.after", "my-work.lists.after", "my-work.side"];

const EXTENSION = `
export default function register(sdk) {
	const { h } = sdk.vue;
	const probe = (test) => ({
		props: ["horizon", "persona", "homeKind"],
		setup(p) {
			return () =>
				h(
					"div",
					{
						"data-test": test,
						"data-horizon": p.horizon,
						"data-persona": p.persona || "",
						"data-home-kind": p.homeKind || "",
					},
					test
				);
		},
	});
	for (const name of ${JSON.stringify(SLOTS)}) {
		sdk.slots.add(name, probe("cy-" + name.replace(/\\./g, "-")));
	}
	sdk.slots.add("my-work.side", probe("cy-site-only"), {
		when: (ctx) => ctx.homeKind === "Site",
	});
}
`;

// Pin window.buildsuite_extensions to the probe before the page's boot script (or the dev boot)
// assigns the site's own list.
function withProbeExtension(win) {
	const list = [
		{
			name: "cy_my_work_slots",
			js: `data:text/javascript;charset=utf-8,${encodeURIComponent(EXTENSION)}`,
		},
	];
	Object.defineProperty(win, "buildsuite_extensions", {
		configurable: true,
		get: () => list,
		set: () => {},
	});
}

const probeId = (name) => `cy-${name.replace(/\./g, "-")}`;

describe("My Work: Extension SDK slots", () => {
	it("fills every slot with the tab, the persona and its home kind", () => {
		cy.loginAs("pm");
		cy.visit(appUrl("/home"), { onBeforeLoad: withProbeExtension });
		cy.get('[data-test="my-work-headline"]', { timeout: 30000 }).should("not.be.empty");

		for (const name of SLOTS) {
			cy.dt(probeId(name))
				.should("have.attr", "data-horizon", "today")
				.and("have.attr", "data-persona", "pm")
				.and("have.attr", "data-home-kind", "Office");
		}
		cy.get('[data-test="cy-site-only"]').should("not.exist"); // the PM is of the Office kind

		// In page order: top, under the headline, after the lists; the side slot under the to-dos.
		cy.get(
			'[data-test="cy-my-work-top"], [data-test="my-work-headline"], [data-test="cy-my-work-headline-after"], [data-test="cy-my-work-lists-after"]'
		).then(($els) => {
			expect([...$els].map((el) => el.dataset.test)).to.deep.equal([
				"cy-my-work-top",
				"my-work-headline",
				"cy-my-work-headline-after",
				"cy-my-work-lists-after",
			]);
		});
		cy.get('[data-test="my-work-todos"] ~ div [data-test="cy-my-work-side"]').should("exist");

		// The tab follows the horizon.
		cy.dt("my-work-tab-week").click();
		cy.dt("cy-my-work-top").should("have.attr", "data-horizon", "week");
	});

	it("shows a widget limited to a home kind to that kind only", () => {
		cy.loginAs("site-engineer");
		cy.visit(appUrl("/home"), { onBeforeLoad: withProbeExtension });
		cy.get('[data-test="cy-site-only"]', { timeout: 30000 }).should(
			"have.attr",
			"data-home-kind",
			"Site"
		);
	});

	it("renders nothing without an extension", () => {
		cy.loginAs("pm");
		cy.visitApp("/home");
		cy.get('[data-test="my-work-headline"]', { timeout: 30000 }).should("not.be.empty");
		cy.get('[data-test^="cy-"]').should("not.exist");
	});
});

// BOQ page: the Extension SDK slots boq.detail.toolbar, boq.item.actions and boq.detail.side.
//
// No extension app is needed: the test serves the page a tiny extension module (a data: URL) as
// the site's only frontend extension, before the app boots. It fills each BOQ slot with a probe
// button that writes the props it received into data-* attributes. Without it, the page must look
// as it does today: no row action overlay on a read-only BOQ.
//
// Fixture (idempotent, shared with boq_item_committed.cy.js): an approved BOQ on its own project.
//   buildsuite_core.api.cypress_setup.ensure_cypress_boq_committed

import { appUrl } from "../../src/utils/appRoute";

const api = (method) => `/api/method/${method}`;

const EXTENSION = `
export default function register(sdk) {
	const { h } = sdk.vue;
	const probe = (test) => ({
		props: ["boq", "item", "isEditable"],
		setup(p) {
			return () =>
				h(
					"button",
					{
						type: "button",
						"data-test": test,
						"data-boq": p.boq ? p.boq.id : "",
						"data-item": p.item ? p.item.code : "",
						"data-editable": String(p.isEditable),
					},
					test
				);
		},
	});
	sdk.slots.add("boq.detail.toolbar", probe("cy-boq-toolbar"));
	sdk.slots.add("boq.item.actions", probe("cy-boq-item-action"));
	sdk.slots.add("boq.detail.side", probe("cy-boq-side"));
}
`;

// Pin window.buildsuite_extensions to the probe before the page's boot script (or the dev boot)
// assigns the site's own list.
function withProbeExtension(win) {
	const list = [
		{
			name: "cy_boq_slots",
			js: `data:text/javascript;charset=utf-8,${encodeURIComponent(EXTENSION)}`,
		},
	];
	Object.defineProperty(win, "buildsuite_extensions", {
		configurable: true,
		get: () => list,
		set: () => {},
	});
}

describe("BOQ: Extension SDK slots", () => {
	let fx;

	before(() => {
		cy.loginAs("admin");
		cy.request(api("buildsuite_core.api.cypress_setup.ensure_cypress_boq_committed")).then(
			(res) => {
				fx = res.body.message;
			}
		);
	});

	beforeEach(function () {
		if (!fx) this.skip(); // couldn't provision the BOQ on this site
		cy.loginAs("admin");
	});

	// Open the BOQ (optionally with the probe extension) and its group A, so its item rows render.
	function visitBoq(withProbe = true) {
		cy.visit(appUrl(`/boq/${encodeURIComponent(fx.boq)}`), {
			onBeforeLoad: withProbe ? withProbeExtension : undefined,
		});
		cy.get(`[data-test="boq-group-toggle"][data-code="${fx.group_code}"]`).then(($t) => {
			if ($t.attr("aria-expanded") !== "true") cy.wrap($t).click();
		});
		cy.get(`[data-test="boq-item-committed"][data-code="${fx.item_code}"]`).should("exist");
	}

	it("renders nothing extra when no extension fills the slots", () => {
		visitBoq(false);
		cy.dt("boq-readonly-revision").should("be.visible"); // read-only
		cy.dt("boq-item-actions").should("not.exist"); // read-only: no row overlay at all
		cy.get("[data-test^=cy-boq-]").should("not.exist");
	});

	it("boq.detail.toolbar shows in the tree toolbar with { boq, isEditable }", () => {
		visitBoq();
		cy.dt("cy-boq-toolbar")
			.should("be.visible")
			.and("have.attr", "data-boq", fx.boq)
			.and("have.attr", "data-editable", "false");
		// beside the toolbar's own actions (the read-only note's "+ Revision")
		cy.dt("boq-readonly-revision")
			.closest(".ms-auto")
			.find("[data-test=cy-boq-toolbar]")
			.should("exist");
	});

	it("boq.item.actions shows in each item row's actions, even read-only, with { item, boq }", () => {
		visitBoq();
		cy.get(`[data-test=cy-boq-item-action][data-item="${fx.item_code}"]`)
			.should("exist")
			.and("have.attr", "data-boq", fx.boq)
			.and("have.attr", "data-editable", "false")
			.closest("[data-test=boq-item-actions]")
			.should("exist");
		// A click on the extension's button is its own: it does not open / close the row.
		cy.get(`[data-test=cy-boq-item-action][data-item="${fx.item_code}"]`)
			.parents(".group\\/row")
			.find("[data-test=boq-item-toggle]")
			.invoke("attr", "aria-expanded")
			.then((before) => {
				cy.get(`[data-test=cy-boq-item-action][data-item="${fx.item_code}"]`).click({
					force: true,
				});
				cy.get(`[data-test=cy-boq-item-action][data-item="${fx.item_code}"]`)
					.parents(".group\\/row")
					.find("[data-test=boq-item-toggle]")
					.should("have.attr", "aria-expanded", before);
			});
	});

	it("boq.detail.side shows beside the tree on a wide screen with { boq }", () => {
		cy.viewport(1440, 900);
		visitBoq();
		cy.dt("cy-boq-side").should("be.visible").and("have.attr", "data-boq", fx.boq);
		cy.dt("boq-item-toggle")
			.first()
			.then(($toggle) => {
				cy.dt("cy-boq-side").then(($side) => {
					expect($side[0].getBoundingClientRect().left).to.be.greaterThan(
						$toggle[0].getBoundingClientRect().right
					);
				});
			});
	});

	it("boq.detail.side drops below the tree on a narrow screen", () => {
		cy.viewport(900, 900);
		visitBoq();
		cy.dt("cy-boq-side").should("be.visible");
		cy.dt("boq-item-toggle")
			.last()
			.then(($toggle) => {
				cy.dt("cy-boq-side").then(($side) => {
					expect($side[0].getBoundingClientRect().top).to.be.greaterThan(
						$toggle[0].getBoundingClientRect().bottom
					);
				});
			});
	});
});

// BOQ: the read-only note's "+ Revision" link opens the revision dialog.
//
// An approved (read-only) BOQ shows "Approved — read-only · use + Revision to make changes" above
// the tree. The link used to call a handler that didn't exist, so clicking it did nothing; it now
// opens the same "Create new revision" dialog as the ⋯ menu. The dialog is closed without saving.
//
// Fixture (idempotent, shared with boq_item_committed.cy.js): an approved BOQ on its own project.
//   buildsuite_core.api.cypress_setup.ensure_cypress_boq_committed
// Selector: data-test="boq-readonly-revision" (frontend/src/components/boq/BoqTreeToolbar.vue).

const api = (method) => `/api/method/${method}`;

describe("BOQ: read-only + Revision link", () => {
	let fx;

	before(() => {
		cy.loginAs("admin");
		cy.request(api("buildsuite_core.api.cypress_setup.ensure_cypress_boq_committed")).then(
			(res) => {
				fx = res.body.message;
			}
		);
	});

	it("opens the revision dialog", function () {
		if (!fx) this.skip(); // couldn't provision the BOQ on this site
		cy.loginAs("admin");
		cy.visitApp(`/boq/${encodeURIComponent(fx.boq)}`);
		cy.dt("boq-readonly-revision").should("be.visible").click();
		cy.contains("h2", "Create new revision").should("be.visible");
	});
});

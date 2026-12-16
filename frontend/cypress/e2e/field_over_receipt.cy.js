// Field delivery: over-receipt follows ERPNext's rule (the field over-receipt fix, PR #576, merged
// into develop). The field API's side: get_delivery (buildsuite_core.api.field_deliveries) gives a
// STOCK line `receivable` = what was ordered plus the over-receipt allowance, minus what came; a
// NON-STOCK line none (ERPNext never limits it). With Stock Settings' allowance at 0, a PO of 10
// makes the stock line receivable 10.
//
// The phone screens (the stepper's cap and its "up to N" note in /field) are BuildSuite Pro's:
// buildsuite_pro/frontend/cypress/field_over_receipt.cy.js.
//
// Fixtures (idempotent):
//   buildsuite_core.api.cypress_setup.ensure_cypress_field_receipt
//     -> a submitted PO, nothing received, for 10 of a stock item and 10 of a non-stock item, on
//        its own project "Cypress Field Receipt". The spec never confirms the delivery, so the PO
//        stays unreceived for the next run.
//   buildsuite_core.api.cypress_setup.cypress_over_receipt_settings
//     -> sets Stock Settings' allowance to 0 and clears the over-receive role for the run, returning
//        the old values; the `after` hook puts them back. Never change Stock Settings by hand.
// Persona users: buildsuite_core.api.cypress_setup.ensure_cypress_users
//
// Runs as the admin persona: it sees every project (so no project-team set-up is needed) and,
// with the over-receive role cleared, is held to the allowance like anyone else.

const api = (method) => `/api/method/${method}`;
const SETTINGS = api("buildsuite_core.api.cypress_setup.cypress_over_receipt_settings");

describe("Field delivery API: over-receipt cap", () => {
	let fx;
	let previousSettings;

	before(() => {
		cy.loginAs("admin");
		cy.request({ url: SETTINGS, qs: { allowance: 0, role: "" } }).then((res) => {
			previousSettings = res.body.message;
		});
		cy.request(api("buildsuite_core.api.cypress_setup.ensure_cypress_field_receipt")).then(
			(res) => {
				fx = res.body.message;
			}
		);
	});

	after(() => {
		if (!previousSettings) return;
		cy.loginAs("admin");
		cy.request({
			url: SETTINGS,
			qs: { allowance: previousSettings.allowance, role: previousSettings.role || "" },
		});
	});

	beforeEach(function () {
		if (!fx) this.skip(); // couldn't provision the order on this site
		cy.loginAs("admin");
	});

	it("the server agrees: receivable 10 on the stock line, none on the non-stock line", () => {
		cy.request(
			`${api(
				"buildsuite_core.api.field_deliveries.get_delivery"
			)}?purchase_order=${encodeURIComponent(fx.purchase_order)}`
		).then(({ body }) => {
			const items = body.message.items;
			const stock = items.find((i) => i.item_code === fx.stock_item.item_code);
			const service = items.find((i) => i.item_code === fx.non_stock_item.item_code);
			expect(stock.receivable, "stock line receivable").to.eq(fx.qty);
			expect(service.receivable, "non-stock line receivable").to.eq(null);
		});
	});
});

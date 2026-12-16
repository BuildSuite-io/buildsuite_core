// "Update rate master?" from a Purchase Order (depends on fix/purchase-rate-updates, not yet merged
// into develop: PoRateUpdateModal.vue, PurchaseOrderDetailView.vue, api/rate_master.py
// get_po_rate_updates / update_rates_from_po).
//
//   Procurement Officer: submitting a draft PO whose line rate differs from the item's Rate Master
//     opens the modal; its row shows the % change; confirming sets the Rate Master to the PO rate.
//   PM: on a submitted PO with a difference, the "Update rate master" button opens the same modal.
//   QS: reads the order (on their own project's team) with no Edit / Submit / Cancel, and gets the
//     same button; confirming sets the Rate Master to the PO rate.
//   Foreman: no button (the server offers no rows to someone who may not update rates).
//
// Fixture (idempotent, its own project "Cypress Rate Update"; called before EVERY test):
//   buildsuite_core.api.cypress_setup.ensure_cypress_po_rate_update
//   -> Rate Master CY-RATE-PO put back to 100, an item linked to it, a DRAFT PO at 120 (a new one
//      once the last was submitted) and a SUBMITTED PO at 130, and the Cypress QS and Procurement
//      Officer on the project's team. A slot it couldn't provision is null and that test skips.
// Persona users: buildsuite_core.api.cypress_setup.ensure_cypress_users
//
// The Purchase Order Approval workflow ships active, so "Submit" on a draft is normally its
// transition (no confirm dialog); the plain Submit asks to confirm. The spec handles both.

const api = (method) => `/api/method/${method}`;

// "+20.0%" for 100 -> 120, as PoRateUpdateModal's pctLabel writes it.
const pctLabel = (from, to) => {
	const pct = ((to - from) / from) * 100;
	return `${pct > 0 ? "+" : ""}${pct.toFixed(1)}%`;
};

function rateMasterRate(name) {
	return cy
		.request(
			`${api(
				"frappe.client.get_value"
			)}?doctype=Construction%20Rate%20Master&fieldname=current_rate&filters=${encodeURIComponent(
				JSON.stringify({ name })
			)}`
		)
		.then(({ body }) => Number(body.message.current_rate));
}

function expectModalRow(fx, newRate) {
	cy.dt("po-rate-update-modal")
		.should("be.visible")
		.within(() => {
			cy.contains("h2", "Update rate master?").should("be.visible");
			cy.dt("po-rate-update-row").should("have.length", 1);
			cy.dt("po-rate-update-row")
				.first()
				.should("contain", fx.rate_master)
				.and("contain", fx.item_code)
				.and("contain", pctLabel(fx.base_rate, newRate));
		});
}

describe("Purchase Order: update the Rate Master from the order's rates", () => {
	let fx;

	beforeEach(() => {
		cy.loginAs("admin");
		cy.request(api("buildsuite_core.api.cypress_setup.ensure_cypress_po_rate_update")).then(
			(res) => {
				fx = res.body.message;
			}
		);
	});

	it("Procurement Officer: submitting a draft offers the update, and confirming applies it", function () {
		if (!fx?.draft) this.skip();
		cy.loginAs("procurement");
		cy.visitApp(`/procurement/purchase-orders/${encodeURIComponent(fx.draft)}`);
		cy.dt("page-title").should("be.visible");

		cy.dt("page-actions")
			.contains("button", /^\s*Submit\s*$/)
			.click();
		// The plain Submit confirms first; the workflow transition goes straight on.
		cy.get('[data-test="confirm-accept"], [data-test="po-rate-update-modal"]')
			.first()
			.then(($el) => {
				if ($el.is('[data-test="confirm-accept"]')) cy.wrap($el).click();
			});

		expectModalRow(fx, fx.draft_rate);
		cy.dt("po-rate-update-modal").within(() => {
			// A 20% change is over the default 5% threshold, so the row comes ticked.
			cy.dt("po-rate-update-row").find("input[type=checkbox]").should("be.checked");
			cy.dt("po-rate-update-confirm").should("not.be.disabled").click();
		});

		cy.dt("po-rate-update-modal").should("not.exist");
		cy.contains("Updated 1 Rate Master(s).").should("be.visible");
		cy.loginAs("admin");
		rateMasterRate(fx.rate_master).should("eq", fx.draft_rate);
	});

	it("PM: the 'Update rate master' button on a submitted order opens the same modal", function () {
		if (!fx?.submitted) this.skip();
		cy.loginAs("pm");
		cy.visitApp(`/procurement/purchase-orders/${encodeURIComponent(fx.submitted)}`);
		cy.dt("page-title").should("be.visible");

		cy.dt("po-update-rate-master").should("be.visible").click();
		expectModalRow(fx, fx.submitted_rate);
		// Skip leaves the Rate Master as it was.
		cy.dt("po-rate-update-skip").click();
		cy.dt("po-rate-update-modal").should("not.exist");
		cy.loginAs("admin");
		rateMasterRate(fx.rate_master).should("eq", fx.base_rate);
	});

	it("QS: reads the submitted order without changing it, and updates the Rate Master from it", function () {
		if (!fx?.submitted) this.skip();
		cy.loginAs("qs");
		cy.visitApp(`/procurement/purchase-orders/${encodeURIComponent(fx.submitted)}`);
		cy.dt("page-title").should("be.visible");

		// Read only: none of the order's own actions.
		cy.dt("po-update-rate-master").should("be.visible");
		cy.dt("page-actions").within(() => {
			cy.contains("button", /^\s*(Edit|Submit|Cancel|Delete|Amend)\s*$/).should("not.exist");
		});

		cy.dt("po-update-rate-master").click();
		expectModalRow(fx, fx.submitted_rate);
		cy.dt("po-rate-update-modal").within(() => {
			cy.dt("po-rate-update-row").find("input[type=checkbox]").should("be.checked");
			cy.dt("po-rate-update-confirm").should("not.be.disabled").click();
		});
		cy.dt("po-rate-update-modal").should("not.exist");
		cy.contains("Updated 1 Rate Master(s).").should("be.visible");
		cy.loginAs("admin");
		rateMasterRate(fx.rate_master).should("eq", fx.submitted_rate);
	});

	it("Foreman: no 'Update rate master' button", function () {
		if (!fx?.submitted) this.skip();
		cy.loginAs("foreman");
		// The server offers the Foreman nothing: no rows, or no read on the order at all.
		cy.request({
			url: `${api(
				"buildsuite_core.api.rate_master.get_po_rate_updates"
			)}?purchase_order=${encodeURIComponent(fx.submitted)}`,
			failOnStatusCode: false,
		}).then(({ status, body }) => {
			const readable = status === 200;
			if (readable) {
				expect(body.message.can_update, "can_update").to.eq(false);
				expect(body.message.rows, "rows").to.be.empty;
			} else {
				expect(status, "refused").to.be.oneOf([403, 417]);
			}

			// Any method: the SPA posts its API calls.
			cy.intercept("**/api/method/*get_po_rate_updates*").as("rateOffer");
			cy.visitApp(`/procurement/purchase-orders/${encodeURIComponent(fx.submitted)}`);
			if (readable) {
				// Wait for the order and its rate offer before checking the button is absent.
				cy.dt("page-title").should("be.visible");
				cy.wait("@rateOffer");
			}
		});
		cy.dt("po-update-rate-master").should("not.exist");
		cy.dt("po-rate-update-modal").should("not.exist");
	});
});

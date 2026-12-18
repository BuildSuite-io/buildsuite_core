// The Review thresholds (BuildSuite Core Settings) are editable on the app's Core Settings screen,
// not only in Desk: an admin changes one, saves, and the value survives a reload.

const GET = "/api/method/buildsuite_core.api.core_settings.get_core_settings";
const SET = "/api/method/buildsuite_core.api.core_settings.set_review_thresholds";

describe("Core Settings: Review thresholds", () => {
	let original;

	function api(method, url, body) {
		return cy
			.window()
			.its("csrf_token")
			.then((token) =>
				cy.request({ method, url, headers: { "X-Frappe-CSRF-Token": token }, body })
			);
	}

	before(() => {
		cy.login();
		cy.visitApp("/settings/core");
		api("GET", GET).then((res) => {
			original = res.body.message.review_thresholds;
		});
	});

	after(() => {
		if (!original) return;
		cy.login();
		cy.visitApp("/settings/core");
		api("POST", SET, original);
	});

	beforeEach(() => cy.login());

	// Open Core Settings and wait until the saved thresholds have loaded before editing.
	function openLoaded() {
		cy.intercept(GET).as("load");
		cy.visitApp("/settings/core");
		cy.wait("@load");
	}

	it("an admin changes the rate tolerance, saves, and sees it after a reload", () => {
		// A value no site is likely to have, different from whatever is set now.
		const next = original.review_rate_tolerance === 7.5 ? 8.5 : 7.5;
		openLoaded();
		cy.contains("Review thresholds").should("be.visible");
		cy.contains("Review Rate Tolerance (%)").should("be.visible");
		cy.contains("Review Scope Change Share (%)").should("be.visible");

		cy.contains("button", "Edit").click();
		cy.dt("threshold-input-review_rate_tolerance").clear().type(String(next));
		cy.intercept("POST", SET).as("save");
		cy.contains("button", "Save").click();
		cy.wait("@save").its("response.statusCode").should("eq", 200);
		cy.dt("threshold-review_rate_tolerance").should("contain", `${next}%`);

		cy.reload();
		cy.dt("threshold-review_rate_tolerance").should("contain", `${next}%`);
		api("GET", GET)
			.its("body.message.review_thresholds")
			.should("deep.equal", { ...original, review_rate_tolerance: next });
	});

	it("a negative threshold is refused by the server and nothing is saved", () => {
		openLoaded();
		cy.contains("button", "Edit").click();
		cy.dt("threshold-input-review_scope_change_share").clear().type("-3");
		cy.intercept("POST", SET).as("save");
		cy.contains("button", "Save").click();
		cy.wait("@save").its("response.statusCode").should("not.eq", 200);
		cy.contains("cannot be negative").should("be.visible");
		api("GET", GET)
			.its("body.message.review_thresholds.review_scope_change_share")
			.should("eq", original.review_scope_change_share);
	});
});

// The Subcontractor Bill detail's editors and actions:
// - typing in the billing panel does not re-run the pickers' option queries;
// - attachments upload as private files (a subcontractor's invoice is a financial document).

describe("Subcontractor Bill detail — editors and actions", () => {
	let draft;

	before(() => {
		cy.loginAs("admin");
		cy.request("/api/method/buildsuite_core.api.cypress_setup.ensure_cypress_bills").then(
			(res) => {
				draft = res.body.message.draft;
			}
		);
	});

	it("typing a retention % does not re-query the tax-template or expense-account pickers", function () {
		if (!draft) this.skip();
		cy.loginAs("admin");
		let pickerQueries = 0;
		cy.intercept("POST", "**/api/method/frappe.client.get_list", (req) => {
			const doctype = req.body && req.body.doctype;
			if (doctype === "Purchase Taxes and Charges Template" || doctype === "Account")
				pickerQueries++;
		});
		cy.visitApp(`/subcontractor-bills/${draft}`);
		cy.contains("label", "Retention %").should("be.visible");
		cy.wait(1500); // the pickers' first load
		cy.then(() => {
			pickerQueries = 0;
		});
		cy.contains("label", "Retention %").parent().find("input").clear().type("7.5");
		cy.wait(1500);
		cy.then(() => expect(pickerQueries).to.eq(0));
	});

	it("uploads an attachment as a private file", function () {
		if (!draft) this.skip();
		cy.loginAs("admin");
		// Stub the upload: the check is what the page asks for, without leaving a file behind.
		cy.intercept("POST", "**/api/method/upload_file", (req) => {
			req.reply({ message: { name: "stub", file_url: "/private/files/bill.txt" } });
		}).as("upload");
		cy.visitApp(`/subcontractor-bills/${draft}`);
		cy.contains("button", "+ Upload").should("be.visible");
		cy.get('input[type="file"]').selectFile(
			{ contents: Cypress.Buffer.from("bill"), fileName: "bill.txt" },
			{ force: true }
		);
		cy.wait("@upload").then(({ request }) => {
			const body =
				typeof request.body === "string"
					? request.body
					: new TextDecoder().decode(request.body);
			expect(body).to.match(/name="is_private"\r\n\r\n1/);
		});
	});
});

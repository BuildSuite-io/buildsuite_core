// The Subcontractor Bill detail's editors and actions:
// - typing in the billing panel does not re-run the pickers' option queries;
// - attachments upload as private files (a subcontractor's invoice is a financial document);
// - upload / delete of attachments and Link / Unlink of advances are offered only to someone who
//   may do them (the server refuses everyone else);
// - Make payment's date defaults to the local date, not the UTC one.

const BILLS = "/api/method/buildsuite_core.api.subcontractor_bill";

describe("Subcontractor Bill detail — editors and actions", () => {
	let draft;
	let submitted;

	before(() => {
		cy.loginAs("admin");
		cy.request("/api/method/buildsuite_core.api.cypress_setup.ensure_cypress_bills").then(
			(res) => {
				draft = res.body.message.draft;
				submitted = res.body.message.submitted;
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

	it("a read-only persona is not offered attachment or advance actions", function () {
		if (!draft || !submitted) this.skip();
		cy.loginAs("director");
		[draft, submitted].forEach((bill) => {
			cy.visitApp(`/subcontractor-bills/${bill}`);
			cy.dt("page-title").should("be.visible");
			cy.contains("h3", "Attachments").should("be.visible");
			cy.contains("button", "+ Upload").should("not.exist");
			cy.get('button[title^="Delete "]').should("not.exist");
			cy.contains("button", "Link advance").should("not.exist");
			cy.get('button[title^="Unlink "]').should("not.exist");
		});
	});

	it("Make payment's date is today's local date", function () {
		cy.loginAs("admin");
		cy.request(`${BILLS}.list_bills`).then((res) => {
			const bill = (res.body.message || []).find(
				(b) => b.status === "Submitted" && b.payment_status !== "Paid"
			);
			if (!bill) this.skip();
			// Half an hour after local midnight: east of UTC the UTC date is still yesterday.
			const now = new Date();
			const local = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 0, 30);
			const today = [
				local.getFullYear(),
				String(local.getMonth() + 1).padStart(2, "0"),
				String(local.getDate()).padStart(2, "0"),
			].join("-");
			cy.clock(local.getTime(), ["Date"]);
			cy.visitApp(`/subcontractor-bills/${bill.name}`);
			cy.contains("button", "Make Payment").click();
			cy.contains("h2", "Make payment")
				.parents(".rounded-xl")
				.find('input[type="date"]')
				.should("have.value", today);
		});
	});
});

// Supplier bill detail (Project Finance › Bills › one Purchase Invoice). The Pay dialog offers the
// bill's own company's Bank/Cash accounts (a bill's company follows its project, not the user's
// default) and starts on today's LOCAL date; an advance can't be linked past what the bill still
// owes. Uses its own supplier, and cancels the advance and submitted bill it makes afterwards
// (posted documents are cancelled, not deleted).
const SB = "buildsuite_core.api.supplier_bill";

describe("Supplier bill detail", () => {
	const R = {};
	let token;

	function post(method, body, failOnStatusCode = true) {
		return cy
			.request({
				method: "POST",
				url: `/api/method/${method}`,
				headers: { "X-Frappe-CSRF-Token": token },
				body,
				failOnStatusCode,
			})
			.then((r) => r.body.message);
	}
	function visitBill(options) {
		cy.intercept("**/*supplier_bill.get_bill*").as("bill");
		cy.visitApp(`/project-finance/supplier-bills/${R.bill}`, options);
		cy.wait("@bill");
		cy.dt("page-title").should("contain", R.bill);
	}

	before(() => {
		cy.loginAs("admin");
		cy.visitApp("/");
		cy.window()
			.its("csrf_token")
			.then((t) => (token = t));
		cy.request(
			`/api/resource/Supplier Group?filters=${encodeURIComponent(
				'[["is_group","=",0]]'
			)}&limit_page_length=1`
		).then((r) => {
			const group = r.body.data[0]?.name || "All Supplier Groups";
			const name = "Cypress Bill Supplier";
			cy.request({
				url: `/api/resource/Supplier/${encodeURIComponent(name)}`,
				failOnStatusCode: false,
			}).then((s) => {
				if (s.status === 200) return (R.supplier = name);
				cy.request({
					method: "POST",
					url: "/api/resource/Supplier",
					headers: { "X-Frappe-CSRF-Token": token },
					body: { supplier_name: name, supplier_group: group },
				}).then((x) => (R.supplier = x.body.data.name));
			});
		});
		cy.request(`/api/method/${SB}.list_pay_accounts`).then(
			(r) => (R.account = r.body.message[0]?.name)
		);
		cy.then(() =>
			post(`${SB}.save_bill`, {
				payload: JSON.stringify({
					supplier: R.supplier,
					items: [{ description: "Cypress bill line", qty: 1, rate: 10000 }],
				}),
			}).then((m) => (R.bill = m.name))
		);
		cy.then(() => post(`${SB}.submit_bill`, { name: R.bill }));
		cy.then(() =>
			post(`${SB}.record_advance`, {
				supplier: R.supplier,
				amount: 50000,
				pay_from: R.account,
			}).then((m) => (R.advance = m.payment_entry))
		);
	});

	after(() => {
		if (!token) return;
		cy.loginAs("admin");
		if (R.bill) post(`${SB}.cancel_bill`, { name: R.bill }, false);
		if (R.advance)
			post("frappe.client.cancel", { doctype: "Payment Entry", name: R.advance }, false);
	});

	it("Pay lists the accounts of the bill's own company", () => {
		cy.loginAs("admin");
		let company;
		cy.intercept("**/*supplier_bill.get_bill*", (req) =>
			req.continue((res) => (company = res.body.message.company))
		).as("billRes");
		cy.intercept("**/*supplier_bill.list_pay_accounts*").as("accounts");
		cy.visitApp(`/project-finance/supplier-bills/${R.bill}`);
		cy.wait("@billRes");
		cy.contains("button", /^\s*Pay\s*$/).click();
		cy.wait("@accounts").then(({ request }) => {
			const sent =
				(request.body && request.body.company) ||
				new URL(request.url).searchParams.get("company");
			expect(sent, "company sent to list_pay_accounts").to.eq(company);
		});
		cy.contains("h2", "Pay bill").should("be.visible");
	});

	it("Pay starts on today's local date, not the UTC one", () => {
		// Just after local midnight east of UTC, or just before it west of UTC, the UTC date is
		// another day than the local one.
		const probe = new Date(2026, 11, 19, 12, 0);
		const east = probe.getTimezoneOffset() <= 0;
		const now = east ? new Date(2026, 11, 19, 0, 30) : new Date(2026, 11, 19, 23, 30);
		cy.loginAs("admin");
		cy.clock(now.getTime(), ["Date"]);
		visitBill();
		cy.contains("button", /^\s*Pay\s*$/).click();
		cy.contains("h2", "Pay bill").should("be.visible");
		cy.contains("label", "Date").parent().find("input").should("have.value", "2026-12-19");
	});

	it("an advance can't be linked past what the bill still owes", () => {
		cy.loginAs("admin");
		cy.intercept("**/*supplier_bill.link_advance*", cy.spy().as("link"));
		visitBill();
		cy.contains("button", "Link advance →").click();
		cy.contains("h2", "Link advance payment")
			.parents(".fixed")
			.first()
			.within(() => {
				cy.get("input[type=number]").clear().type("20000");
				cy.contains("button", /^\s*Link\s*$/).click();
				cy.contains("Can't exceed the outstanding").should("be.visible");
			});
		cy.get("@link").should("not.have.been.called");
	});
});

// My Work (/home) and Review (/review), prototype V3 S479-S484.
// My Work runs against the real api.my_work / api.todo. Review's list and detail are driven with a
// stubbed queue so the decision flow is tested without depending on the site's data; who may
// decide is the server's and is covered by tests/test_review.py.

const ITEM = {
	key: "mr:MAT-MR-CY-0001",
	kind: "mr",
	kind_label: "Material request",
	doctype: "Material Request",
	name: "MAT-MR-CY-0001",
	title: "Cement and steel",
	sub: "₹ 40,000.00 · 2 lines",
	project: "PRJ-CY",
	project_name: "Tower A",
	from_user: "cypress-site-engineer@buildsuite.test",
	from_name: "Sita Engineer",
	at: "2026-11-30 10:00:00",
	urgent: true,
	state: "Pending Approval",
	checks: [
		{ ok: false, text: "20 Nos of Cement is already at site" },
		{ ok: true, text: "Every line carries a cost code" },
	],
	to_decide: 1,
	clean: false,
	actions: {
		approve: "Approve",
		send_back: "Send back",
		approve_action: "Approve",
		send_back_action: "Reject",
		reason_required: true,
		finish_in_core: false,
	},
	route: "/procurement/material-requests/MAT-MR-CY-0001",
};
const CLEAN = {
	...ITEM,
	key: "boq:BOQ-CY-0001",
	kind: "boq",
	kind_label: "Estimate",
	name: "BOQ-CY-0001",
	title: "Tower A estimate",
	urgent: false,
	checks: [{ ok: true, text: "12 lines, ₹ 9,00,000.00 in total" }],
	to_decide: 0,
	clean: true,
	route: "/boq/BOQ-CY-0001",
};

function stubQueue() {
	const queue = {
		mine: { scope: "mine", items: [ITEM, CLEAN], kinds: [{ kind: "mr", label: "Material requests", count: 1 }, { kind: "boq", label: "Estimates", count: 1 }], counts: { mine: 2 } },
		others: { scope: "others", items: [], kinds: [], counts: { mine: 2 } },
		done: { scope: "done", items: [], kinds: [], counts: { mine: 2 } },
	};
	cy.intercept("GET", "**/buildsuite_core.api.review.get_review_queue*", (req) => {
		const scope = new URL(req.url).searchParams.get("scope") || "mine";
		req.reply({ message: queue[scope] });
	}).as("queue");
	cy.intercept("GET", "**/buildsuite_core.api.review.get_review_item*", (req) => {
		const name = new URL(req.url).searchParams.get("name");
		const it = [ITEM, CLEAN].find((i) => i.name === name);
		req.reply({ message: { ...it, waiting: true, lines: it.kind === "mr" ? [{ item_code: "CEM", item_name: "Cement", uom: "Nos", qty: 50, rate: 400, amount: 20000, amount_text: "₹ 20,000.00", at_site: 20 }] : undefined } });
	}).as("item");
	cy.intercept("GET", "**/buildsuite_core.api.review.get_review_count*", { message: 2 });
}

describe("My Work", () => {
	beforeEach(() => {
		cy.viewport(1366, 900);
		cy.login();
	});

	it("is the home: a headline, three horizons and the to-dos panel", () => {
		cy.visitApp("/home");
		cy.dt("my-work-headline").should("not.be.empty");
		cy.dt("my-work-tab-today").should("have.attr", "aria-selected", "true");
		cy.dt("my-work-tab-week").click().should("have.attr", "aria-selected", "true");
		cy.contains("h2", "Coming up").should("be.visible");
		cy.dt("my-work-tab-month").click();
		cy.dt("my-work-todos").should("be.visible");
		cy.title().should("contain", "My Work");
	});

	it("adds a to-do with a date in words, files it under its horizon, and closes it", () => {
		const text = `Cypress call the supplier ${Date.now()}`;
		cy.visitApp("/home");
		cy.dt("my-work-todo-input").type(`${text} in 3 days{enter}`);
		cy.dt("my-work-todo-note").should("contain", "This week");
		cy.dt("my-work-tab-week").click();
		cy.contains("[data-test=my-work-todo]", text).should("be.visible").find("input[type=checkbox]").check();
		cy.contains("[data-test=my-work-todo]", text).should("not.exist");
	});

	it("leads the side panel with My Work, Review after it", () => {
		cy.visitApp("/home");
		cy.dt("nav-group-main").find("[data-test^=nav-item-]").then(($items) => {
			const keys = [...$items].map((el) => el.dataset.test);
			// An extension may sit between them (Park does, second); Review follows My Work.
			expect(keys[0]).to.equal("nav-item-my-work");
			expect(keys.indexOf("nav-item-review")).to.be.greaterThan(0);
		});
		cy.dt("nav-item-review").should("have.attr", "href").and("match", /\/review$/);
	});
});

describe("Review", () => {
	beforeEach(() => {
		cy.viewport(1366, 900);
		cy.login();
		stubQueue();
	});

	it("lists what waits on me with its checks, urgent first, and filters by kind", () => {
		cy.visitApp("/review");
		cy.dt("review-summary").should("contain", "2 waiting on you");
		cy.dt(`review-row-${ITEM.key}`).should("contain", "Cement and steel").and("contain", "1 to decide").and("contain", "Urgent");
		cy.dt(`review-row-${ITEM.key}`).should("contain", "20 Nos of Cement is already at site");
		cy.dt("review-kind-boq").click();
		cy.dt(`review-row-${ITEM.key}`).should("not.exist");
		cy.dt(`review-row-${CLEAN.key}`).should("be.visible");
	});

	it("opens an item: checks, lines with what is at site, and the server's actions", () => {
		cy.visitApp(`/review?item=${ITEM.key}`);
		cy.dt("review-detail-title").should("have.text", "Cement and steel");
		cy.dt("review-check-flag").should("contain", "already at site");
		cy.dt("review-detail").contains("td", "20").should("have.class", "text-warning-700");
		cy.dt("review-approve").should("contain", "Approve");
		cy.dt("review-back").click();
		cy.location("search").should("not.contain", "item=");
	});

	it("send back needs a reason, then posts it", () => {
		cy.intercept("POST", "**/buildsuite_core.api.review.decide", (req) => {
			expect(req.body).to.include({ kind: "mr", name: ITEM.name, decision: "send_back" });
			expect(req.body.reason).to.equal("20 bags are already at site");
			req.reply({ message: { ok: true, message: "Sent MAT-MR-CY-0001 back with your note." } });
		}).as("decide");
		cy.visitApp(`/review?item=${ITEM.key}`);
		cy.dt("review-send-back").click();
		cy.dt("review-send-back-confirm").should("be.disabled");
		cy.dt("review-note").type("20 bags are already at site");
		cy.dt("review-send-back-confirm").should("not.be.disabled").click();
		cy.wait("@decide");
		cy.dt("review-notice").should("contain", "back with your note");
		cy.dt("review-actions").should("not.exist");
	});

	it("shows a refusal from Core instead of pretending it worked", () => {
		cy.intercept("POST", "**/buildsuite_core.api.review.decide", {
			statusCode: 403,
			body: { exc_type: "PermissionError", _server_messages: JSON.stringify([JSON.stringify({ message: "You cannot approve this material request." })]) },
		});
		cy.visitApp(`/review?item=${ITEM.key}`);
		cy.dt("review-approve").click();
		cy.dt("review-notice").should("contain", "cannot approve");
		cy.dt("review-approve").should("exist");
	});

	it("approves the clean ones together", () => {
		cy.intercept("POST", "**/buildsuite_core.api.review.approve_clean", (req) => {
			expect(JSON.parse(req.body.items)).to.deep.equal([{ kind: "boq", name: CLEAN.name }]);
			req.reply({ message: { done: [CLEAN.key], refused: [] } });
		}).as("clean");
		cy.visitApp("/review");
		cy.dt("review-clean-banner").should("contain", "1 clean");
		cy.dt("review-approve-clean").click();
		cy.wait("@clean");
		cy.contains("Approved 1 clean item.").should("be.visible");
	});
});

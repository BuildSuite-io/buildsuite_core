// A persona's Document visibility (which projects' orders, receipts, requests, work orders, bills
// and invoices its users see) is set on the persona screen, next to Project visibility: an admin
// changes it, saves, and the value survives a reload. A new persona starts on "Follow project
// visibility".

const PERSONA = "Quantity Surveyor";
const FOLLOW = "Follow project visibility";
const ALL = "All projects' documents";

describe("Persona: Document visibility", () => {
	beforeEach(() => cy.login());

	after(() => {
		// Put the seeded value back.
		cy.login();
		cy.visitApp(`/settings/personas/${encodeURIComponent(PERSONA)}`);
		cy.dt("document-visibility").should("be.visible").select(FOLLOW);
		cy.button("Save changes").click();
		cy.location("pathname").should("match", /\/settings\/personas$/);
	});

	it("shows the setting next to Project visibility, saves it and keeps it after a reload", () => {
		cy.visitApp(`/settings/personas/${encodeURIComponent(PERSONA)}`);
		cy.dt("project-visibility").should("be.visible");
		cy.dt("document-visibility").should("be.visible").and("have.value", FOLLOW);
		cy.contains("The documents of the projects they see.").should("be.visible");

		cy.dt("document-visibility").select(ALL);
		cy.contains(
			"Every project's documents, even when they see only their team's projects."
		).should("be.visible");
		cy.button("Save changes").click();
		cy.location("pathname").should("match", /\/settings\/personas$/);

		cy.visitApp(`/settings/personas/${encodeURIComponent(PERSONA)}`);
		cy.dt("document-visibility").should("have.value", ALL);
	});

	it("a new persona starts on Follow project visibility", () => {
		cy.visitApp("/settings/personas/new");
		cy.dt("document-visibility").should("be.visible").and("have.value", FOLLOW);
	});
});

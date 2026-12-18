// The Dashboard (/dashboard) shows the persona's own tiles from api.home.get_home_dashboard:
// the snapshot, the call to action and the alerts, above the overview it always had. The server
// picks the tiles for the persona; the page shows what it is sent and routes inside the app.

const API = "**/api/method/buildsuite_core.api.home.get_home_dashboard*";

function visitDashboard() {
	cy.intercept(API).as("home");
	cy.visitApp("/dashboard");
	return cy.wait("@home").its("response.body.message");
}

describe("Dashboard persona tiles", () => {
	["director", "pm", "site-engineer"].forEach((persona) => {
		it(`shows the ${persona}'s snapshot, call to action and alerts`, () => {
			cy.loginAs(persona);
			visitDashboard().then((dash) => {
				expect(dash.snapshot, "snapshot").to.have.length(4);
				cy.dt("dashboard-snapshot-tile").should("have.length", dash.snapshot.length);
				dash.snapshot.forEach((t) =>
					cy.dt("dashboard-snapshot").should("contain", t.label)
				);

				cy.dt("dashboard-cta")
					.should("contain", dash.cta.title)
					.invoke("attr", "href")
					.should((href) => expect(href.endsWith(dash.cta.to), href).to.eq(true));

				cy.dt("dashboard-alert").should("have.length", dash.alerts.length);
				dash.alerts.forEach((a) => cy.dt("dashboard-alert").should("contain", a.title));
			});
			// The overview it always had is still there.
			cy.contains("h2", "Tasks in progress").should("be.visible");
		});
	});

	it("an alert opens its page inside the app, without a full reload", () => {
		cy.loginAs("site-engineer");
		visitDashboard().then((dash) => {
			const alert = dash.alerts.find((a) => a.key === "progress");
			cy.window().then((win) => {
				win.__noReload = true;
			});
			cy.dt("dashboard-alert").contains(alert.title).click();
			cy.location("pathname").should("match", /\/progress-entries$/);
			cy.window().its("__noReload").should("eq", true);
		});
	});

	it("hides each section the server sends empty", () => {
		cy.loginAs("pm");
		cy.intercept(API, (req) =>
			req.continue((res) => {
				res.body.message.snapshot = [];
				res.body.message.alerts = [];
				res.body.message.cta = null;
			})
		).as("home");
		cy.visitApp("/dashboard");
		cy.wait("@home");
		cy.contains("h2", "Tasks in progress").should("be.visible");
		cy.dt("dashboard-snapshot").should("not.exist");
		cy.dt("dashboard-cta").should("not.exist");
		cy.dt("dashboard-alert").should("not.exist");
	});
});

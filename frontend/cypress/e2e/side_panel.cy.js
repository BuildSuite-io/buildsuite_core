// The side panel (prototype V3, S479) and its extension points (SDK 1.7): the short leading group,
// the Workspaces fold, badges, sdk.nav.add following permissions, and the shell.overlay slot.
//
// Requires the persona test users (bench execute buildsuite_core.api.cypress_setup.ensure_cypress_users)
// and the demo extension (examples/buildsuite_demo_extension) installed on the site.

const WS_OPEN_KEY = "bs-nav-workspaces-open";

function visitFresh(path, storage = {}) {
	cy.visitApp(path);
	cy.window().then((win) => {
		win.localStorage.removeItem(WS_OPEN_KEY);
		for (const [k, v] of Object.entries(storage)) win.localStorage.setItem(k, v);
	});
	cy.reload();
	// exists, not visible: on a phone the panel is a closed drawer until the menu button opens it
	cy.dt("nav-group-main").should("exist");
}

describe("Side panel — layout", () => {
	beforeEach(() => {
		cy.viewport(1366, 900);
		cy.login();
	});

	it("leads with My Work, then extension items by order, then Insights", () => {
		visitFresh("/home");
		cy.dt("nav-group-main").within(() => {
			cy.get("[data-test^=nav-item-]")
				.first()
				.should("have.attr", "data-test", "nav-item-my-work");
			cy.get("[data-test=nav-item-my-work]")
				.should("have.attr", "href")
				.and("match", /\/home$/);
		});
		cy.dt("nav-group-main")
			.find("[data-test^=nav-item-]")
			.then(($items) => {
				const keys = [...$items].map((el) => el.dataset.test);
				const demo = keys.indexOf("nav-item-demo");
				expect(demo, "demo item in the leading group").to.be.greaterThan(0);
				const insights = keys.indexOf("nav-item-insights");
				if (insights >= 0) expect(demo).to.be.lessThan(insights);
			});
	});

	it("shows an extension's badge, and hides it in the collapsed rail", () => {
		visitFresh("/home", { "bs-nav-collapsed": "0" });
		cy.dt("nav-item-demo")
			.find("[data-test=nav-badge]")
			.should("be.visible")
			.and("have.text", "3");
		cy.contains("button", "Collapse").click();
		cy.dt("nav-item-demo").find("[data-test=nav-badge]").should("not.be.visible");
		cy.get("button[title='Expand sidebar']").click();
	});

	it("never shows an item whose route does not exist", () => {
		visitFresh("/home");
		cy.get("[data-test=nav-item-demo-missing]").should("not.exist");
	});

	it("folds the workspaces, closed by default, and remembers the choice", () => {
		visitFresh("/home");
		cy.dt("nav-group-toggle-workspaces").should("have.attr", "aria-expanded", "false");
		cy.dt("nav-group-workspaces").find("[data-test^=nav-item-]").should("not.exist");
		cy.dt("nav-group-toggle-workspaces").click();
		cy.dt("nav-group-workspaces")
			.find("[data-test^=nav-item-]")
			.should("have.length.greaterThan", 0);
		cy.reload();
		cy.dt("nav-group-toggle-workspaces").should("have.attr", "aria-expanded", "true");
	});

	it("opens the fold on its own while you are inside a workspace", () => {
		visitFresh("/procurement");
		cy.dt("nav-group-toggle-workspaces").should("have.attr", "aria-expanded", "true");
		cy.dt("nav-item-procurement").should("have.class", "active");
	});

	it("keeps the old routes working", () => {
		for (const path of ["/home", "/projects", "/procurement", "/settings", "/insights"]) {
			cy.visitApp(path);
			cy.get("[data-test=nav-group-main]").should("be.visible");
			cy.contains("Page not found").should("not.exist");
		}
	});

	it("is a drawer on a phone: hidden until the menu button opens it", () => {
		cy.viewport(390, 844);
		visitFresh("/home");
		cy.dt("nav-item-my-work").should("not.be.visible");
		cy.get("button[aria-label='Open menu']").click();
		cy.dt("nav-item-my-work").should("be.visible");
		cy.dt("nav-item-my-work").click();
		cy.dt("nav-item-my-work").should("not.be.visible");
	});
});

describe("Side panel — items follow permissions", () => {
	beforeEach(() => cy.viewport(1366, 900));

	it("an admin sees the demo item that points at an admin-only page", () => {
		cy.loginAs("admin");
		visitFresh("/home", { [WS_OPEN_KEY]: "1" });
		cy.dt("nav-item-demo-admin").should("be.visible");
	});

	it("a foreman, who cannot open that page, does not", () => {
		cy.loginAs("foreman");
		visitFresh("/home", { [WS_OPEN_KEY]: "1" });
		cy.dt("nav-group-workspaces").should("be.visible");
		cy.get("[data-test=nav-item-demo-admin]").should("not.exist");
		// and the page itself still refuses a deep link, as before
		cy.visitApp("/settings/personas");
		cy.location("pathname").should("not.include", "/settings/personas");
	});

	it("each workspace row is one the role may open", () => {
		cy.loginAs("foreman");
		visitFresh("/home", { [WS_OPEN_KEY]: "1" });
		cy.request(
			"/api/method/buildsuite_core.api.workspace_setting.get_visible_workspaces"
		).then((res) => {
			const visible = (res.body.message || []).map((w) => w.slug);
			cy.dt("nav-group-workspaces")
				.find("[data-test^=nav-item-]")
				.each(($el) => {
					const slug = $el[0].dataset.test.replace("nav-item-", "");
					if (slug.startsWith("demo")) return;
					expect(visible, `foreman may see ${slug}`).to.include(slug);
				});
		});
	});
});

describe("shell.overlay", () => {
	beforeEach(() => {
		cy.viewport(1366, 900);
		cy.login();
	});

	it("is mounted on every page and stays mounted across navigation", () => {
		cy.visitApp("/home");
		cy.dt("demo-overlay").should("be.visible").and("have.attr", "data-pages", "1");
		cy.dt("nav-item-demo").click();
		cy.location("pathname").should("include", "demo-extension");
		cy.dt("demo-overlay")
			.should("have.attr", "data-pages", "2")
			.and("contain", "demo-extension");
	});

	it("Flow's own launcher is kept out of the app", () => {
		cy.visitApp("/home");
		cy.get("body").then(($b) => {
			const launcher = $b.find("flow-launcher")[0];
			if (launcher) cy.wrap(launcher).should("not.be.visible");
		});
	});
});

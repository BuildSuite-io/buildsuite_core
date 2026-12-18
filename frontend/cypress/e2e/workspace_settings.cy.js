// Workspace Setting: switch workspace, add a shortcut and a report that opens a page in the app,
// save, reload, and find both saved. Cleans up after itself through the same screen.

const SUFFIX = Date.now().toString(36);
const SHORTCUT = `Cy shortcut ${SUFFIX}`;
const REPORT = `Cy page ${SUFFIX}`;

function openEquipment() {
	cy.visitApp("/settings/workspaces");
	cy.get('[data-test="ws-tab-equipment"]', { timeout: 30000 }).click();
	cy.dt("ws-tab-equipment").should("have.attr", "aria-current", "true");
}

function saveChanges() {
	cy.dt("ws-unsaved").should("be.visible");
	cy.dt("save-btn").should("not.be.disabled").click();
	cy.contains("Changes saved", { timeout: 20000 });
	cy.dt("ws-unsaved").should("not.exist");
}

describe("Workspace Setting", () => {
	beforeEach(() => {
		cy.loginAs("admin");
	});

	it("saves a new shortcut and a page report for the selected workspace", () => {
		openEquipment();
		cy.dt("save-btn").should("be.disabled"); // nothing to save yet

		cy.dt("ws-add-shortcut").click();
		cy.dt("ws-shortcut-label").last().type(SHORTCUT);
		cy.dt("ws-shortcut-route").last().type("/machinery");

		cy.dt("ws-add-report").click();
		cy.dt("ws-report-kind").last().select("page");
		cy.dt("ws-report-label").last().type(REPORT);
		cy.dt("ws-report-route").last().type("/machinery-usage");
		cy.dt("ws-tab-equipment").find('[title="Unsaved changes"]').should("exist");

		saveChanges();

		cy.reload();
		cy.get('[data-test="ws-tab-equipment"]', { timeout: 30000 }).click();
		cy.dt("ws-shortcut-label").should(($inputs) => {
			expect([...$inputs].map((i) => i.value)).to.include(SHORTCUT);
		});
		cy.dt("ws-report-label").should(($inputs) => {
			expect([...$inputs].map((i) => i.value)).to.include(REPORT);
		});
		cy.dt("ws-report-row")
			.filter((_, row) => [...row.querySelectorAll("input")].some((i) => i.value === REPORT))
			.find('[data-test="ws-report-route"]')
			.should("have.value", "/machinery-usage");

		// The shortcut shows on the Equipment page.
		cy.visitApp("/equipment");
		cy.dt("workspace-shortcuts").should("contain", SHORTCUT);
	});

	it("labels the counts, shows icon names and has no ERPNext workspaces or toggle", () => {
		cy.visitApp("/settings/workspaces");
		cy.get('[data-test="ws-tab-site-execution"]', { timeout: 30000 }).click();
		cy.dt("ws-count-legend")
			.should("be.visible")
			.and("contain", "Shortcuts · Reports · Records");
		cy.dt("ws-erpnext-nav").should("not.exist");
		cy.get('[data-test="ws-tab-accounting"]').should("not.exist");
		// A legacy emoji icon shows as its Core icon name, and showing it is not an edit.
		cy.dt("ws-shortcut-row")
			.find('input[list="ws-icon-names"]')
			.each(($input) => {
				expect($input.val(), "icon name").to.match(/^[a-z0-9-]*$/);
			});
		cy.dt("save-btn").should("be.disabled");
	});

	after(() => {
		cy.loginAs("admin");
		openEquipment();
		for (const [row, label] of [
			["ws-shortcut-row", SHORTCUT],
			["ws-report-row", REPORT],
		]) {
			cy.get("body").then(($body) => {
				const match = [...$body.find(`[data-test="${row}"]`)].find((r) =>
					[...r.querySelectorAll("input")].some((i) => i.value === label)
				);
				if (match) cy.wrap(match).find('[aria-label="Remove"]').click();
			});
		}
		cy.get("body").then(($body) => {
			if ($body.find('[data-test="ws-unsaved"]').length) saveChanges();
		});
	});
});

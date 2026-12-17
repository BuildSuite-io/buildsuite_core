// Schedule (Gantt) page checks. Each test seeds its own project and tasks over the REST API and
// deletes them afterwards.

const seeded = [];

// POST/DELETE need the session's CSRF token, which the SPA exposes on window once loaded.
function withCsrf(fn) {
	cy.visitApp("/schedule");
	cy.get("h1", { timeout: 60000 }).should("be.visible");
	return cy.window().then((win) => fn(win.csrf_token));
}

function insert(token, doctype, doc) {
	return cy
		.request({
			method: "POST",
			url: `/api/resource/${encodeURIComponent(doctype)}`,
			headers: { "X-Frappe-CSRF-Token": token },
			body: doc,
		})
		.its("body.data.name")
		.then((name) => {
			seeded.unshift({ doctype, name });
			return name;
		});
}

// A project (start .. end) with one Activity task per [subject, start, end].
function seedProject(start, end, tasks = []) {
	return withCsrf((token) =>
		insert(token, "Project", {
			project_name: `Cypress Schedule ${Date.now()}`,
			expected_start_date: start,
			expected_end_date: end,
		}).then((project) => {
			const names = {};
			tasks.forEach(([subject, s, e]) =>
				insert(token, "Task", {
					subject,
					project,
					type: "Activity",
					exp_start_date: s,
					exp_end_date: e,
				}).then((name) => (names[subject] = name))
			);
			return cy.wrap(null).then(() => ({ project, names }));
		})
	);
}

function openSchedule(project) {
	cy.intercept("GET", "**/*get_project_schedule*").as("sched");
	cy.visitApp(`/schedule?project=${project}`);
	cy.wait("@sched");
}

describe("Schedule (Gantt)", () => {
	beforeEach(() => cy.login());

	after(() => {
		cy.login();
		withCsrf((token) =>
			seeded.forEach(({ doctype, name }) =>
				cy.request({
					method: "DELETE",
					url: `/api/resource/${encodeURIComponent(doctype)}/${encodeURIComponent(
						name
					)}`,
					headers: { "X-Frappe-CSRF-Token": token },
					failOnStatusCode: false,
				})
			)
		);
	});

	it("Month and Quarter zoom label each month / quarter once", () => {
		seedProject("2026-01-05", "2026-12-18", [
			["Long activity", "2026-01-05", "2026-12-18"],
		]).then(({ project }) => {
			openSchedule(project);
			cy.contains("button", /^Month$/).click();
			// The month row ("Jan 26") and the sub-tick row ("Jan") name the same months.
			cy.get('div.relative.border-b[style="height: 24px;"] > div.absolute').then(
				($months) => {
					const months = [...$months].map((el) => el.innerText.trim().split(" ")[0]);
					cy.get('div.relative[style="height: 32px;"] > div.absolute').then(($ticks) => {
						expect([...$ticks].map((el) => el.innerText.trim())).to.deep.equal(months);
					});
				}
			);
			cy.contains("button", /^Quarter$/).click();
			cy.get('div.relative[style="height: 32px;"] > div.absolute').then(($ticks) => {
				const labels = [...$ticks].map((el) => el.innerText.trim());
				labels.slice(1).forEach((l, i) => expect(l).not.to.equal(labels[i]));
			});
		});
	});
});

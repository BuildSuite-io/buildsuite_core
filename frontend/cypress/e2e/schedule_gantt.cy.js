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
	const title = `Cypress Schedule ${Date.now()}`;
	return withCsrf((token) =>
		insert(token, "Project", {
			project_name: title,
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
			return cy.wrap(null).then(() => ({ project, title, names }));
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

	// Today is the local date, not the UTC one: half an hour after local midnight the marker sits on
	// the new day and a task due the day before is overdue. (East of UTC the UTC date is still the
	// day before at that time; in a UTC timezone the check passes either way.)
	it("Today marker and overdue use the local date", () => {
		seedProject("2026-12-01", "2026-12-31", [
			["Due yesterday", "2026-12-10", "2026-12-17"],
			["Starts today", "2026-12-18", "2026-12-24"],
		]).then(({ project, names }) => {
			cy.clock(new Date(2026, 11, 18, 0, 30).getTime(), ["Date"]);
			openSchedule(project);
			cy.get(`[data-bar-task-id="${names["Starts today"]}"]`)
				.invoke("css", "left")
				.then((left) => {
					cy.get("div.w-px.bg-danger-500\\/60.pointer-events-none")
						.invoke("css", "left")
						.should("equal", left);
				});
			cy.get(`[data-bar-task-id="${names["Due yesterday"]}"]`)
				.invoke("attr", "title")
				.should("contain", "OVERDUE");
		});
	});

	// The Revisions menu hides Save from a user who can't edit any task on the schedule (here: a
	// project with no tasks); Enter in the name field must not save either.
	it("Enter in the revision name doesn't save when Save is hidden", () => {
		seedProject("2026-12-01", "2026-12-31").then(({ project }) => {
			cy.intercept("POST", "**/*save_revision*").as("saveRevision");
			openSchedule(project);
			cy.contains("button", "Revisions").click();
			cy.get('input[aria-label="Revision name"]').should("be.visible");
			cy.contains("button", /^Save$/).should("not.exist");
			cy.get('input[aria-label="Revision name"]').type("Baseline{enter}");
			cy.wait(1000);
			cy.get("@saveRevision.all").should("have.length", 0);
			cy.contains("No saved revisions yet").should("be.visible");
		});
	});

	// Switching project while the first one's schedule is still loading: the late response must
	// not replace the schedule of the project now picked.
	it("A slow load of the previous project doesn't overwrite the one picked since", () => {
		seedProject("2026-12-01", "2026-12-31", [["Alpha task", "2026-12-02", "2026-12-09"]]).then(
			({ project: first }) => {
				seedProject("2026-12-01", "2026-12-31", [
					["Beta task", "2026-12-03", "2026-12-10"],
				]).then(({ title: second }) => {
					cy.intercept(
						{
							method: "GET",
							url: "**/*get_project_schedule*",
							query: { project: first },
						},
						(req) => req.on("response", (res) => res.setDelay(4000))
					).as("firstLoad");
					cy.visitApp(`/schedule?project=${first}`);
					cy.get(".rounded-t-lg .desk-link-picker button", { timeout: 60000 })
						.first()
						.click();
					cy.get(".desk-link-picker-popover")
						.should("be.visible")
						.within(() => cy.get("input").first().type(second));
					cy.get(".desk-link-picker-popover")
						.contains('[role="option"], li', second)
						.click();
					cy.contains("Beta task").should("be.visible");
					cy.wait("@firstLoad");
					cy.wait(500);
					cy.contains("Beta task").should("be.visible");
					cy.contains("Alpha task").should("not.exist");
				});
			}
		);
	});
});

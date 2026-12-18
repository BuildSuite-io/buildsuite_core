// Task detail page (views/TaskDetailView.vue). Each test seeds its own project and tasks over the
// REST API and deletes them afterwards.

const seeded = [];

// POST/DELETE need the session's CSRF token, which the SPA exposes on window once loaded.
function withCsrf(fn) {
	cy.visitApp("/tasks");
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
			// a deadlock with another writer (a 500 that rolled back) is worth one more try
			retryOnStatusCodeFailure: true,
		})
		.its("body.data.name")
		.then((name) => {
			seeded.unshift({ doctype, name });
			return name;
		});
}

// A project with one task (start .. end) and, optionally, progress entries [[pct, date], ...].
function seedTask(start, end, entries = []) {
	const title = `Cypress TaskDetail ${Date.now()}`;
	return withCsrf((token) =>
		insert(token, "Project", { project_name: title, expected_start_date: "2026-01-01" }).then(
			(project) =>
				insert(token, "Task", {
					subject: `${title} task`,
					project,
					type: "Activity",
					exp_start_date: start,
					exp_end_date: end,
				}).then((task) => {
					entries.forEach(([pct, date]) =>
						insert(token, "Task Progress Entry", {
							task,
							entry_date: date,
							cumulative_progress: pct,
						})
					);
					return cy.wrap(null).then(() => ({ project, task, token }));
				})
		)
	);
}

function openTask(task) {
	cy.visitApp(`/tasks/${task}`);
	cy.get("h1", { timeout: 60000 }).should("be.visible");
}

describe("Task detail page", () => {
	beforeEach(() => cy.login());

	it("raises no error toast when the dependency read is refused", () => {
		seedTask("2027-01-10", "2027-02-10").then(({ task }) => {
			const refusal = "You need the 'read' permission on Task to perform this action.";
			cy.intercept("GET", "**/*get_task_dependencies*", {
				statusCode: 403,
				body: {
					exc_type: "PermissionError",
					_server_messages: JSON.stringify([JSON.stringify({ message: refusal })]),
				},
			}).as("deps");
			openTask(task);
			cy.wait("@deps");
			cy.wait(500);
			// a toast would show now (and leave after 4 s), so look once, without retrying
			cy.get("body").then(($b) => expect($b.text()).not.to.contain(refusal));
		});
	});

	it("counts every progress entry, past the first 20", () => {
		const entries = Array.from({ length: 22 }, (_, i) => [
			i + 1,
			`2026-11-${String(i + 1).padStart(2, "0")}`,
		]);
		seedTask("2026-11-01", "2027-01-31", entries).then(({ task }) => {
			openTask(task);
			cy.contains("· 22 entries total").should("be.visible");
			cy.contains("View all 22").should("be.visible");
		});
	});

	it("shows the newest entry of a day as the latest", () => {
		seedTask("2026-11-01", "2027-01-31", [
			[10, "2026-12-01"],
			[20, "2026-12-01"],
		]).then(({ task }) => {
			openTask(task);
			cy.contains("Latest:").parent().should("contain", "20% on");
		});
	});

	it("dates a new progress entry today in the user's timezone", () => {
		seedTask("2026-11-01", "2027-01-31").then(({ task }) => {
			// half an hour after local midnight: the UTC date is still yesterday east of Greenwich
			cy.clock(new Date(2026, 11, 18, 0, 30).getTime(), ["Date"]);
			openTask(task);
			cy.dt("file-progress-entry").click();
			cy.get('[data-field="entry_date"] input').should("have.value", "2026-12-18");
		});
	});

	it("dates the New Progress Entry page today in the user's timezone", () => {
		cy.clock(new Date(2026, 11, 18, 0, 30).getTime(), ["Date"]);
		cy.visitApp("/progress-entries/new");
		cy.get('[data-field="entry_date"] input', { timeout: 60000 }).should(
			"have.value",
			"2026-12-18"
		);
	});

	it("saves a Milestone whose due date is before the old start", () => {
		seedTask("2027-01-10", "2027-02-10").then(({ task }) => {
			openTask(task);
			cy.contains("button", /^\s*Edit\s*$/).click();
			cy.get('[data-field="task_type"] select').select("Milestone");
			cy.get('[data-field="end_date"] input').clear().type("2027-01-05");
			cy.contains("footer button", "Save").click();
			cy.contains("Task updated").should("be.visible");
			cy.request(`/api/resource/Task/${task}`)
				.its("body.data")
				.should((d) => {
					expect(d.exp_start_date.slice(0, 10)).to.eq("2027-01-05");
					expect(d.exp_end_date.slice(0, 10)).to.eq("2027-01-05");
				});
		});
	});

	it("shows a start-date error under Start in any language", () => {
		seedTask("2027-01-10", "2027-02-10").then(({ task }) => {
			openTask(task);
			cy.window().then((win) => {
				win.translated_messages = {
					...(win.translated_messages || {}),
					"Start date ({0}) can't be before the {1} start date ({2}).":
						"La date de début ({0}) ne peut pas être antérieure à la date de début du {1} ({2}).",
				};
			});
			cy.contains("button", /^\s*Edit\s*$/).click();
			cy.get('[data-field="start_date"] input').clear().type("2025-12-01");
			cy.contains("footer button", "Save").click();
			cy.get('[data-field="start_date"] [data-field-error]').should(
				"contain",
				"La date de début"
			);
			cy.get('[data-field="end_date"] [data-field-error]').should("not.exist");
		});
	});

	it("says why a delete was refused", () => {
		seedTask("2027-01-10", "2027-02-10").then(({ project, task, token }) => {
			insert(token, "Task", {
				subject: "Cypress TaskDetail successor",
				project,
				exp_start_date: "2027-02-11",
				exp_end_date: "2027-02-20",
			}).then((succ) =>
				cy.request({
					method: "POST",
					url: "/api/method/buildsuite_core.api.schedule.add_task_predecessor",
					headers: { "X-Frappe-CSRF-Token": token },
					body: { task: succ, predecessor: task },
				})
			);
			openTask(task);
			cy.contains("button", /^\s*Delete\s*$/).click();
			cy.confirmAccept();
			cy.contains("is linked with Task").should("be.visible");
			cy.location("pathname").should("contain", `/tasks/${task}`);
		});
	});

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
});

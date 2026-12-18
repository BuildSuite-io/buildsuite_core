// To-dos list rows: a long title stays in its own column (clamped, never overflowing) and doesn't
// run under the assignee avatar + advance button at the row's end — at phone and desktop width.
// The list is stubbed so the spec needs no to-do data on the site.

const ME = "cypress-admin@buildsuite.test";
const row = (name, description, extra = {}) => ({
	name,
	description,
	status: "Open",
	priority: "High",
	date: "2026-01-05",
	allocated_to: ME,
	allocated_to_name: "Cypress Admin",
	assigned_by: ME,
	assigned_by_name: "Cypress Admin",
	read: false,
	created_at: "2026-01-01 09:00:00",
	...extra,
});
const TODOS = [
	row(
		"cy-todo-long-1",
		"Assignment for CRM Deal CRM-DEAL-2026-00001: follow up with the client on the revised quotation and confirm the scope",
		{
			reference_type: "Project",
			reference_name: "CY-PROJ-0001",
			reference_label: "Cypress layout project",
		}
	),
	row(
		"cy-todo-long-2",
		"Assignment for CRM Lead CRM-LEAD-2026-00004 — call back about the tender",
		{
			priority: "Medium",
		}
	),
	row("cy-todo-short", "Short one", { priority: "Low", read: true }),
];

describe("To-dos list — row layout", () => {
	beforeEach(() => {
		cy.intercept("POST", "**/buildsuite_core.api.todo.list_todos", {
			message: { me: ME, can_see_all: true, todos: TODOS },
		});
		cy.loginAs("admin");
	});

	for (const [w, h] of [
		[375, 812],
		[1280, 800],
	]) {
		it(`title and actions don't overlap at ${w}px`, () => {
			cy.viewport(w, h);
			cy.visitApp("/todo");
			cy.get('[data-test="todo-row-title"]').should("have.length", TODOS.length);
			cy.get("article").each(($row) => {
				const title = $row.find('[data-test="todo-row-title"]')[0];
				const actions = $row.find('[data-test="todo-row-actions"]')[0];
				const t = title.getBoundingClientRect();
				const a = actions.getBoundingClientRect();
				expect(t.right, "title ends before the actions column").to.be.at.most(
					a.left + 0.5
				);
				expect(a.right, "actions inside the row").to.be.at.most(
					$row[0].getBoundingClientRect().right + 0.5
				);
				expect(title.scrollWidth, "title doesn't overflow its box").to.be.at.most(
					title.clientWidth + 1
				);
			});
		});
	}
});

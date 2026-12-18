// The Stage Planning detail page (StagePlanningDetailView) against a stubbed stage: the stage, its
// project, the project's tasks and the activity feed are served by cy.intercept, so each check
// needs no data on the site and leaves none behind. Writes are intercepted too.
//
// Requires the persona test users:
//   bench --site <site> execute buildsuite_core.api.cypress_setup.ensure_cypress_users

const STAGE = "STG-CY-STUB-1";
const PROJECT = "PROJ-CY-STUB";

function stageDoc(over = {}) {
	return {
		doctype: "Stage Planning",
		name: STAGE,
		stage_name: "Cypress stub stage",
		project: PROJECT,
		workflow_state: "Draft",
		owner: "someone-else@example.com",
		// A window around today, so a date-derived status would read "In Progress".
		planned_start: "2020-01-01",
		planned_end: "2099-12-31",
		planned_task_count: 2,
		mean_progress: 0,
		description: "",
		dependencies: [],
		delay_reasons: [],
		stage_planning_tasks: [
			{ name: "row1", task: "TASK-CY-STUB-1", planned_qty: 100, qty_unit: "%" },
			{ name: "row2", task: "TASK-CY-STUB-2", planned_qty: 100, qty_unit: "%" },
		],
		...over,
	};
}

const TASKS = [
	{ name: "TASK-CY-STUB-1", subject: "Stub task one", task_status: "Yet To Start", progress: 0 },
	{ name: "TASK-CY-STUB-2", subject: "Stub task two", task_status: "Yet To Start", progress: 0 },
];

const FULL_ACCESS = { can_write: true, can_delete: true };

// Serve the page's reads for the stub stage; everything else goes to the site. access is
// what get_stage_access answers for the stage.
function stubStage(doc, tasks = TASKS, access = FULL_ACCESS) {
	cy.intercept(
		{
			method: "GET",
			pathname: "/api/method/frappe.client.get",
			query: { doctype: "Stage Planning" },
		},
		{ body: { message: doc } }
	).as("stage");
	cy.intercept(
		{
			method: "GET",
			pathname: "/api/method/frappe.client.get",
			query: { doctype: "Project" },
		},
		{ body: { message: { name: PROJECT, project_name: "Cypress stub project" } } }
	);
	cy.intercept({ method: "POST", pathname: "/api/method/frappe.client.get_list" }, (req) => {
		const body = typeof req.body === "string" ? JSON.parse(req.body) : req.body;
		const project = JSON.stringify(body?.filters || []).includes(PROJECT);
		if (body?.doctype === "Task" && project) return req.reply({ message: tasks });
		if (body?.doctype === "Stage Planning" && project) return req.reply({ message: [] });
		return req.continue();
	});
	cy.intercept(
		{ method: "GET", pathname: "/api/method/frappe.client.get_value" },
		{
			body: {
				message: { expected_start_date: "2020-01-01", expected_end_date: "2099-12-31" },
			},
		}
	);
	cy.intercept(
		{
			method: "GET",
			pathname:
				"/api/method/buildsuite_core.buildsuite_core.doctype.stage_planning.stage_planning.get_stage_activity",
		},
		{ body: { message: [] } }
	);
	cy.intercept(
		{
			method: "GET",
			pathname:
				"/api/method/buildsuite_core.buildsuite_core.doctype.stage_planning.stage_planning.get_stage_access",
		},
		{ body: { message: access } }
	);
}

function openStage(persona, doc, tasks, access) {
	cy.loginAs(persona);
	stubStage(doc, tasks, access);
	cy.visitApp(`/stage-plannings/${STAGE}`);
	cy.dt("page-title").should("contain", doc.stage_name);
}

const header = () => cy.dt("page-title").parent();

describe("Stage Planning detail", () => {
	beforeEach(() => cy.viewport(1440, 900));

	// The badge beside the approval state uses the list's rule (the stage's mean task
	// progress), not the planned dates.
	it("shows the same status as the stage list", () => {
		openStage("pm", stageDoc({ mean_progress: 0 }));
		header().should("contain", "Not Started").and("not.contain", "In Progress");

		openStage("pm", stageDoc({ mean_progress: 40, planned_end: "2020-06-30" }));
		header().should("contain", "In Progress").and("not.contain", "Complete");

		openStage("pm", stageDoc({ mean_progress: 100 }));
		header().should("contain", "Completed");
	});

	// The Tasks KPI counts a task as done the way the list's done / total chip does: at 100%
	// progress or when Completed.
	it("counts a Completed task as done in the Tasks KPI", () => {
		openStage("pm", stageDoc(), [
			{ ...TASKS[0], task_status: "Completed", progress: 0 },
			{ ...TASKS[1], task_status: "In Progress", progress: 40 },
		]);
		cy.contains("div", "done ·").within(() => {
			cy.get("span").eq(0).should("have.text", "1");
			cy.get("span").eq(1).should("have.text", "1");
		});
	});

	// A planned progress typed inline is saved quietly without a reload; saving the task picker
	// right after must keep it, not write back the value the page loaded.
	it("keeps a typed planned progress when the task picker saves", () => {
		openStage("pm", stageDoc());
		const saves = [];
		cy.intercept(
			{ method: "POST", pathname: "/api/method/frappe.client.set_value" },
			(req) => {
				saves.push(typeof req.body === "string" ? JSON.parse(req.body) : req.body);
				req.reply({ message: stageDoc() });
			}
		).as("save");
		cy.get('input[type="number"]').first().type("{selectall}55");
		cy.wait("@save");
		cy.contains("button", "Add/Remove Tasks").click();
		cy.contains("button", "Save selection").click();
		cy.wait("@save").then(() => {
			const rows = saves[saves.length - 1].fieldname.stage_planning_tasks;
			expect(rows.find((r) => r.task === "TASK-CY-STUB-1").planned_qty).to.eq(55);
		});
	});

	// A planned start before the project's start is shown on the Planned start field.
	it("shows a planned start outside the project on its field", () => {
		openStage("pm", stageDoc());
		cy.dt("page-actions").contains("button", "Edit").click();
		cy.contains("h2", "Edit stage")
			.parents(".shadow-fp-lg")
			.first()
			.within(() => {
				cy.get('input[type="date"]').first().type("2019-06-01");
				cy.contains("button", "Save").click();
				cy.contains("label", "Planned start")
					.parent()
					.should("contain", "can't be before the project start date");
			});
	});

	// A refused transition shows the server's message, not the raw exception line.
	it("shows the server's message when a workflow action fails", () => {
		openStage("pm", stageDoc());
		cy.intercept(
			{ method: "POST", pathname: "/api/method/frappe.model.workflow.apply_workflow" },
			{
				statusCode: 417,
				body: {
					exc_type: "WorkflowTransitionError",
					exception:
						"frappe.model.workflow.WorkflowTransitionError: Not a valid Workflow Action",
					_server_messages: JSON.stringify([
						JSON.stringify({
							message: "Not a valid Workflow Action",
							raise_exception: 1,
						}),
					]),
				},
			}
		);
		cy.dt("page-actions").contains("button", "Submit for Approval").click();
		cy.confirmAccept();
		// The toast reads the message alone (it disappears after a few seconds, so check its text
		// rather than wait for the exception line to be gone).
		cy.contains("span", "Not a valid Workflow Action").should(
			"have.text",
			"Not a valid Workflow Action"
		);
	});

	// The site team submits only the stages they created (the workflow's own-only condition):
	// on another user's draft the Submit button would only fail.
	it("offers the site team Submit for Approval on their own drafts only", () => {
		openStage("site-engineer", stageDoc({ owner: "someone-else@example.com" }));
		cy.dt("page-actions").should("contain", "Stage Review");
		cy.dt("page-actions").should("not.contain", "Submit for Approval");

		openStage("site-engineer", stageDoc({ owner: "cypress-site-engineer@buildsuite.test" }));
		cy.dt("page-actions").should("contain", "Submit for Approval");

		// Leadership submits any draft.
		openStage("pm", stageDoc({ owner: "someone-else@example.com" }));
		cy.dt("page-actions").should("contain", "Submit for Approval");
	});

	// The reject modal says what happens next: the stage is final, Revise makes a corrected copy.
	it("tells the approver that Revise makes a corrected copy after a rejection", () => {
		openStage("pm", stageDoc({ workflow_state: "Pending Approval" }));
		cy.dt("page-actions").contains("button", "Reject").click();
		cy.dt("reject-reason-input")
			.parents(".shadow-fp-lg")
			.first()
			.should("contain", "Use Revise afterwards to make a corrected copy.")
			.and("not.contain", "cannot be revised");
	});

	// A Rejected or Cancelled stage is a final record: its task list is read-only, like an
	// Approved one.
	it("shows the task list read-only on a Rejected or Cancelled stage", () => {
		[
			["Rejected", "Locked — stage is rejected"],
			["Cancelled", "Locked — stage is cancelled"],
		].forEach(([state, label]) => {
			openStage("pm", stageDoc({ workflow_state: state, reject_reason: "Scope is wrong" }));
			cy.contains(label).should("be.visible");
			cy.contains("button", "Add/Remove Tasks").should("not.exist");
			cy.get('input[type="number"]').should("have.length", 2).and("be.disabled");
		});
	});

	// The site team may change only their own stages. The server says so per stage
	// (get_stage_access); on a teammate's draft Edit, Delete and the task controls are hidden.
	it("hides Edit, Delete and the task controls when the server refuses changes", () => {
		// A name of its own, so the title check waits for this stage and not a cached one.
		const other = stageDoc({
			stage_name: "Teammate draft",
			owner: "someone-else@example.com",
		});
		openStage("site-engineer", other, TASKS, { can_write: false, can_delete: false });
		cy.dt("page-actions").should("contain", "Stage Review");
		cy.dt("page-actions").should("not.contain", "Edit").and("not.contain", "Delete");
		cy.contains("button", "Add/Remove Tasks").should("not.exist");
		cy.get('input[type="number"]').should("have.length", 2).and("be.disabled");

		const own = stageDoc({ owner: "cypress-site-engineer@buildsuite.test" });
		openStage("site-engineer", own, TASKS, { can_write: true, can_delete: true });
		cy.dt("page-actions").should("contain", "Edit").and("contain", "Delete");
		cy.contains("button", "Add/Remove Tasks").should("be.visible");
		cy.get('input[type="number"]').first().should("not.be.disabled");
	});
});

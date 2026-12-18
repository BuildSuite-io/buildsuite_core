// The project page shows the project in full however it is reached. A page that read the same
// project in another shape first (a Work Package page reads only its id and name; a subproject's
// "Subproject of" banner reads its parent) used to decide the shape the project page got, so the
// page opened with no category, dates or status.
//
// Needs the Commercial Project Template (as template_seed.cy.js does).

function withToken(fn) {
	cy.window()
		.its("csrf_token")
		.then((token) => fn({ "X-Frappe-CSRF-Token": token }));
}

describe("Project page: reached from another page", () => {
	let parent;
	let sub;
	let parentName;
	let workPackage;

	before(() => {
		const stamp = Date.now();
		parentName = `ProjectDetail Nav Parent ${stamp}`;
		cy.login();
		cy.visitApp("/projects");
		withToken((headers) => {
			const make = (body) =>
				cy
					.request({ method: "POST", url: "/api/resource/Project", headers, body })
					.its("body.data.name");
			make({
				project_name: parentName,
				is_group: 1,
				project_category: "Commercial",
				expected_start_date: "2026-01-05",
				expected_end_date: "2027-12-31",
			}).then((name) => {
				parent = name;
				make({
					project_name: `ProjectDetail Nav Sub ${stamp}`,
					parent_project: name,
					expected_start_date: "2026-02-02",
					expected_end_date: "2026-12-31",
				}).then((s) => {
					sub = s;
				});
				cy.request({
					method: "POST",
					url: "/api/method/buildsuite_core.utils.project.import_project_template",
					headers,
					body: { project: name, work_packages: 1, stages: 0, tasks: 0 },
				});
				cy.request({
					url: "/api/method/frappe.client.get_list",
					qs: {
						doctype: "Work Package",
						filters: JSON.stringify([["project", "=", name]]),
						fields: JSON.stringify(["name"]),
						limit_page_length: 1,
					},
				})
					.its("body.message.0.name")
					.then((wp) => {
						workPackage = wp;
					});
			});
		});
	});

	after(() => {
		if (!parent) return;
		cy.login();
		cy.visitApp("/projects");
		withToken((headers) => {
			cy.request({
				url: "/api/method/frappe.client.get_list",
				qs: {
					doctype: "Work Package",
					filters: JSON.stringify([["project", "=", parent]]),
					fields: JSON.stringify(["name"]),
					limit_page_length: 0,
				},
			}).then((res) =>
				(res.body.message || []).forEach((wp) =>
					cy.request({
						method: "DELETE",
						url: `/api/resource/Work Package/${encodeURIComponent(wp.name)}`,
						headers,
						failOnStatusCode: false,
					})
				)
			);
			[sub, parent].filter(Boolean).forEach((name) =>
				cy.request({
					method: "DELETE",
					url: `/api/resource/Project/${encodeURIComponent(name)}`,
					headers,
					failOnStatusCode: false,
				})
			);
		});
	});

	const showsTheParentInFull = () => {
		cy.location("pathname").should("include", `/projects/${parent}`);
		cy.contains("h1", parentName).should("be.visible");
		cy.contains("Commercial").should("be.visible");
	};

	it("opened from one of its Work Packages", () => {
		cy.login();
		cy.visitApp(`/work-packages/${encodeURIComponent(workPackage)}`);
		cy.get(`a[href$="/projects/${parent}"]`, { timeout: 30000 }).first().click();
		showsTheParentInFull();
	});

	it("opened from a subproject's Subproject of banner", () => {
		cy.login();
		cy.visitApp(`/projects/${encodeURIComponent(sub)}`);
		cy.contains("button", "Open parent", { timeout: 30000 }).click();
		showsTheParentInFull();
	});

	it("a subproject's breadcrumb names its parent and links to it", () => {
		cy.login();
		cy.visitApp(`/projects/${encodeURIComponent(sub)}`);
		cy.get("nav a", { timeout: 30000 })
			.filter(`[href$="/projects/${parent}"]`)
			.should("contain", parentName)
			.click();
		showsTheParentInFull();
	});
});

import { createRouter, createWebHistory } from "vue-router";
import { FIELD_ROUTE } from "./route";

// The Field app's screens, under /field (prototype S231/S493/S497). Route names follow the
// prototype's site-* names with field-; FieldApp.vue holds each one's title and parent.
const routes = [
	{ path: "/", name: "field-home", component: () => import("./views/FieldHomeView.vue") },
	{
		path: "/projects",
		name: "field-projects",
		component: () => import("./views/FieldProjectsView.vue"),
	},
	{
		path: "/p/:projectId",
		name: "field-project-home",
		component: () => import("./views/FieldProjectHomeView.vue"),
		props: true,
	},
	{
		path: "/p/:projectId/tasks/:taskId",
		name: "field-task-progress",
		component: () => import("./views/FieldTaskProgressView.vue"),
		props: true,
	},
	{
		path: "/p/:projectId/deliveries/new",
		name: "field-receipt-new",
		component: () => import("./views/FieldUnmatchedReceiptView.vue"),
		props: true,
	},
	{
		path: "/p/:projectId/deliveries/:poId",
		name: "field-receipt",
		component: () => import("./views/FieldReceiptView.vue"),
		props: true,
	},
	{
		path: "/p/:projectId/documents/:docId",
		name: "field-document",
		component: () => import("./views/FieldDocumentViewerView.vue"),
		props: true,
	},
	{
		path: "/tasks",
		name: "field-my-tasks",
		component: () => import("./views/FieldMyTasksView.vue"),
	},
	{
		path: "/review",
		name: "field-reviews",
		component: () => import("./views/FieldReviewListView.vue"),
	},
	{
		path: "/review/:kind/:id",
		name: "field-review",
		component: () => import("./views/FieldReviewView.vue"),
		props: true,
	},
	{
		path: "/p/:projectId/:flow",
		name: "field-flow",
		component: () => import("./views/FieldFlowView.vue"),
		props: true,
	},
	// Money follows the person, not the site: outside any project.
	{
		path: "/money/petty-cash",
		name: "field-petty-cash",
		component: () => import("./views/FieldPettyCashView.vue"),
	},
	{
		path: "/money/expenses",
		name: "field-expenses",
		component: () => import("./views/FieldExpensesView.vue"),
	},
	{ path: "/:rest(.*)*", redirect: "/" },
];

export default createRouter({
	history: createWebHistory(FIELD_ROUTE),
	routes,
	scrollBehavior: () => ({ top: 0 }),
});

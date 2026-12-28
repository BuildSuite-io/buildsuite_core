import { createRouter, createWebHistory } from "vue-router";
import { instrumentRoutes } from "@/sdk/views";
import { useSessionStore } from "@/stores/session";
import { useDataStore } from "@/stores";
import { usePermissions } from "@/composables/usePermissions";
import { getDoctypePermissions } from "@/data/workspaceSettingApi";
import { getLoginUrl } from "@/utils/session";
import { APP_ROUTE, APP_TITLE } from "@/utils/appRoute";
import { __ } from "@/utils/translate";
import { setRouteCheck } from "@/router/access";
import { installRouteProgress } from "@/utils/routeProgress";

// The Project Finance pages behind /project-finance/:section and /project-finance/report/:slug,
// named as their headings.
const FINANCE_SECTION_TITLES = {
	overview: "Finance Overview",
	expenses: "Expenses",
	invoices: "Invoices",
	bills: "Bills",
	payments: "Payments",
	customers: "Customers",
	suppliers: "Suppliers",
};
const FINANCE_REPORT_TITLES = {
	pnl: "Profit & Loss",
	position: "Financial Position",
	aged: "Receivables & Payables",
	petty: "Petty Cash Statement",
	expenses: "Expense Summary",
	cashbank: "Cash & Bank Statement",
};

// Per-route browser title (route name -> label, or a function of the route for a page whose
// name depends on its params). Every route needs one, or its tab reads only "BuildSuite Core".
// Detail pages get a generic label here; the view overrides it with the record name via
// usePageTitle. A route an installed app adds (sdk routes.add) may set meta.title.
// The Procurement reports Stock offers too (/stock/report/:slug).
const STOCK_REPORT_SLUGS = ["site-stock", "consumption-by-cost-code"];

const PAGE_TITLES = {
	"app-home": "My Work",
	review: "Review",
	dashboard: "Dashboard",
	todo: "To-dos",
	"todo-detail": "To-do",
	notifications: "Notifications",
	"notification-detail": "Notification",
	projects: "Projects",
	"project-new": "New Project",
	"project-detail": "Project",
	"project-progress-report": "Progress Report",
	"project-site-dashboard": "Project Dashboard",
	"work-packages": "Work Packages",
	"wp-new": "New Work Package",
	"wp-detail": "Work Package",
	tasks: "Tasks",
	"task-new": "New Task",
	"task-detail": "Task",
	"stage-plannings": "Stage Planning",
	"stage-planning-new": "New Stage",
	"stage-planning-detail": "Stage Planning",
	"stage-planning-review": "Stage Review",
	"progress-entries": "Task Progress Entries",
	"progress-entry-new": "New Progress Entry",
	"progress-entry-detail": "Task Progress Entry",
	schedule: "Schedule",
	sco: "Scope Change Orders",
	"sco-new": "Raise Scope Change Order",
	"sco-detail": "Scope Change Order",
	boq: "Bill of Quantities",
	"boq-detail": "BOQ",
	"boq-import": "Import BOQ",
	tenders: "Tenders",
	"tender-new": "New Tender",
	"tender-detail": "Tender",
	"tender-edit": "Edit Tender",
	quotations: "Quotations",
	"quotation-new": "New Quotation",
	"quotation-detail": "Quotation",
	"quotation-edit": "Edit Quotation",
	"rate-master": "Rate Master",
	"rate-master-detail": "Rate Master",
	assembly: "Assemblies",
	"assembly-new": "New Assembly",
	"assembly-detail": "Assembly",
	"payment-term-templates": "Payment terms templates",
	"site-execution": "Site Execution",
	"project-dashboard": "Project Dashboard",
	"report-stub": "Report",
	"report-delay-analysis": "Delay Analysis",
	estimation: "Estimation",
	sales: "Sales",
	customers: "Customers",
	leads: "Leads",
	"lead-detail": "Lead",
	procurement: "Procurement",
	"procurement-dashboard": "Procurement Dashboard",
	items: "Items",
	"material-consumption-new": "New Material Issue",
	"material-consumption-detail": "Material Issue",
	"material-consumption-edit": "Edit Material Issue",
	"stock-dashboard": "Stock Dashboard",
	"stock-entries": "Stock Entries",
	"stock-entry-new": "New Stock Entry",
	"stock-entry-detail": "Stock Entry",
	"stock-entry-edit": "Edit Stock Entry",
	warehouses: "Warehouses",
	"item-groups": "Item Groups",
	"item-group-detail": "Item Group",
	"stock-ledger": "Stock Ledger",
	"stock-report": "Stock Report",
	equipment: "Equipment",
	"equipment-dashboard": "Equipment Dashboard",
	machinery: "Machinery",
	"machinery-new": "New Machinery",
	"machinery-detail": "Machinery",
	"machinery-usage": "Machinery Usage",
	"machinery-usage-new": "Log Machinery Usage",
	"machinery-usage-detail": "Machinery Usage",
	subcontract: "Subcontract",
	"subcontract-dashboard": "Subcontractor Dashboard",
	subcontractors: "Subcontractors",
	"subcontractor-new": "New Subcontractor",
	"subcontractor-detail": "Subcontractor",
	"subcontractor-work-orders": "Work Orders",
	"subcontractor-work-order-new": "New Work Order",
	"subcontractor-work-order-detail": "Work Order",
	"subcontractor-work-order-edit": "Edit Work Order",
	"measurement-books": "Measurement Books",
	"measurement-book-new": "New Measurement Book",
	"measurement-book-detail": "Measurement Book",
	"measurement-book-edit": "Edit Measurement Book",
	"subcontractor-manpower": "Subcontractor Manpower",
	"subcontractor-manpower-new": "New Subcontractor Manpower",
	"subcontractor-manpower-detail": "Subcontractor Manpower",
	"subcontractor-manpower-edit": "Edit Subcontractor Manpower",
	"subcontract-labour-count": "Subcontractor Labour Count",
	"subcontractor-bills": "Subcontractor Bills",
	"subcontractor-bill-new": "New Subcontractor Bill",
	"subcontractor-bill-detail": "Subcontractor Bill",
	"subcontractor-bill-edit": "Edit Subcontractor Bill",
	workforce: "Workforce",
	"field-employees": "Field Employees",
	"field-employee-new": "New Field Employee",
	"field-employee-detail": "Field Employee",
	crews: "Crews",
	"crew-new": "New Crew",
	"crew-detail": "Crew",
	"field-attendance": "Field Attendance",
	"field-attendance-new": "New Field Attendance",
	"field-attendance-detail": "Field Attendance",
	"labour-attendance": "Labour Attendance Register",
	"overtime-attendance": "Overtime Attendance Register",
	"attendance-summary": "Site Attendance Summary",
	"labour-cost-summary": "Labour Cost Summary",
	"workforce-dashboard": "Workforce Dashboard",
	timesheets: "Timesheets",
	"timesheet-new": "New Timesheet",
	"timesheet-import": "Import Timesheets",
	"timesheet-detail": "Timesheet",
	"timesheet-edit": "Edit Timesheet",
	"scope-change": "Scope Change",
	"project-finance": "Project Finance",
	"petty-cash": "Petty Cash",
	stock: "Stock",
	subcontractor: "Subcontractor",
	labour: "Labour",
	financials: "Financials",
	reports: "Reports",
	settings: "Settings",
	"settings-companies": "Companies",
	"settings-company-new": "New Company",
	"settings-company-detail": "Company",
	"settings-users": "Users",
	"settings-user-new": "New User",
	"settings-doc": "Settings",
	"settings-core": "Core Settings",
	"settings-app-icon-diagnostics": "App Icon Diagnostics",
	"settings-terms": "Terms & Conditions",
	"settings-workspaces": "Workspace Setting",
	"settings-project-categories": "Project Categories",
	"settings-project-category-new": "New Project Category",
	"settings-project-category-detail": "Project Category",
	"settings-project-category-template": "Project Template",
	"settings-personas": "Personas",
	"settings-persona-new": "New Persona",
	"settings-persona-detail": "Persona",
	forbidden: "Access Denied",
	"not-found": "Not Found",
	// Estimation, Sales
	"estimate-template": "Estimate Templates",
	"estimate-template-new": "New Estimate Template",
	"estimate-template-detail": "Estimate Template",
	"tender-print": "Print Tender",
	"quotation-print": "Print Quotation",
	// Insights + reports
	insights: "Insights",
	"report-view": (to) => to.params.report || "Report",
	"report-cost-vs-budget": "Cost vs Budget by Cost Code",
	// Procurement
	"material-requests": "Material Requests",
	"material-request-new": "New Material Request",
	"material-request-detail": "Material Request",
	"material-request-edit": "Edit Material Request",
	rfqs: "Requests for Quotation",
	"rfq-new": "New Request for Quotation",
	"rfq-detail": "Request for Quotation",
	"rfq-edit": "Edit Request for Quotation",
	"rfq-print": "Print Request for Quotation",
	"supplier-quotations": "Supplier Quotations",
	"supplier-quotation-new": "New Supplier Quotation",
	"supplier-quotation-detail": "Supplier Quotation",
	"supplier-quotation-edit": "Edit Supplier Quotation",
	"supplier-quotation-comparison": "Supplier Quotation Comparison",
	"purchase-orders": "Purchase Orders",
	"purchase-order-new": "New Purchase Order",
	"purchase-order-detail": "Purchase Order",
	"purchase-order-edit": "Edit Purchase Order",
	"purchase-order-print": "Print Purchase Order",
	"procurement-supplier-bills": "Supplier Bills",
	"purchase-receipts": "Purchase Receipts",
	"purchase-receipt-new": "New Purchase Receipt",
	"purchase-receipt-detail": "Purchase Receipt",
	"purchase-receipt-edit": "Edit Purchase Receipt",
	"procurement-report": "Procurement Report", // the view sets the report's own name
	// Subcontract
	"subcontractor-work-order-print": "Print Work Order",
	// Project Finance
	"finance-section": (to) => FINANCE_SECTION_TITLES[to.params.section] || "Project Finance",
	// The generic workspace page: the workspace's own label.
	workspace: (to) => useDataStore().workspaceInfo(to.params.slug)?.name || "Workspace",
	"finance-report": (to) => FINANCE_REPORT_TITLES[to.params.slug] || "Finance Report",
	"client-bills": "Client Claims",
	"client-bill": "Client Claim",
	"client-bill-print": "Print Client Claim",
	"finance-invoice-new": "New Invoice",
	"finance-invoice-edit": "Edit Invoice",
	"finance-invoice": "Invoice",
	"finance-invoice-print": "Print Invoice",
	"finance-supplier-bill-new": "New Supplier Bill",
	"finance-supplier-bill-edit": "Edit Supplier Bill",
	"finance-supplier-bill": "Supplier Bill",
	// Generic records (any allow-listed doctype)
	"records-list": (to) => to.params.doctype || "Records",
	"record-new": (to) => (to.params.doctype ? `New ${to.params.doctype}` : "New Record"),
	"record-edit": (to) => to.params.name || to.params.doctype || "Record",
	// Settings
	"settings-project": "Project Settings",
	"settings-finance-accounts": "Bank & Cash Accounts",
};

const routes = [
	{
		path: "/",
		// Named so an installed app's extension can add pages inside the shell (sdk.routes.add).
		name: "shell",
		component: () => import("@/layouts/DeskShell.vue"),
		children: [
			{ path: "", redirect: "/home" },
			// My Work: the home for every role (prototype V3). Review: the decisions waiting on me.
			{ path: "home", name: "app-home", component: () => import("@/views/MyWorkView.vue") },
			{ path: "review", name: "review", component: () => import("@/views/ReviewView.vue") },
			{
				path: "dashboard",
				name: "dashboard",
				component: () => import("@/views/DashboardView.vue"),
			},
			{
				path: "projects",
				name: "projects",
				component: () => import("@/views/ProjectsView.vue"),
			},
			{
				path: "projects/new",
				name: "project-new",
				component: () => import("@/views/NewProjectView.vue"),
			},
			{
				path: "projects/:id",
				name: "project-detail",
				component: () => import("@/views/ProjectDetailView.vue"),
				props: true,
			},
			{
				// The project at a glance: status, latest photos, site diary and calendar.
				path: "projects/:id/dashboard",
				name: "project-site-dashboard",
				component: () => import("@/views/ProjectSiteDashboardView.vue"),
				props: true,
				meta: { requiresLeadership: true, keepScroll: true },
			},
			{
				path: "projects/:id/progress-report",
				name: "project-progress-report",
				component: () => import("@/views/ProgressReportView.vue"),
				props: true,
			},
			{
				path: "work-packages",
				name: "work-packages",
				component: () => import("@/views/WorkPackagesView.vue"),
			},
			{
				path: "work-packages/new",
				name: "wp-new",
				component: () => import("@/views/NewWorkPackageView.vue"),
			},
			{
				path: "work-packages/:id",
				name: "wp-detail",
				component: () => import("@/views/WorkPackageDetailView.vue"),
				props: true,
			},
			{ path: "tasks", name: "tasks", component: () => import("@/views/TasksView.vue") },
			{
				path: "notifications",
				name: "notifications",
				component: () => import("@/views/NotificationsListView.vue"),
			},
			{
				path: "notifications/:id",
				name: "notification-detail",
				component: () => import("@/views/NotificationDetailView.vue"),
				props: true,
			},
			{
				path: "tasks/new",
				name: "task-new",
				component: () => import("@/views/NewTaskView.vue"),
			},
			{
				path: "tasks/:id",
				name: "task-detail",
				component: () => import("@/views/TaskDetailView.vue"),
				props: true,
			},
			{
				path: "stage-plannings",
				name: "stage-plannings",
				component: () => import("@/views/StagePlanningsView.vue"),
			},
			{
				path: "stage-plannings/new",
				name: "stage-planning-new",
				component: () => import("@/views/NewStagePlanningView.vue"),
			},
			{
				path: "stage-plannings/:id",
				name: "stage-planning-detail",
				component: () => import("@/views/StagePlanningDetailView.vue"),
				props: true,
			},
			{
				path: "stage-plannings/:id/review",
				name: "stage-planning-review",
				component: () => import("@/views/StageReviewView.vue"),
				props: true,
			},
			{
				path: "progress-entries",
				name: "progress-entries",
				component: () => import("@/views/TaskProgressEntriesView.vue"),
			},
			{
				path: "progress-entries/new",
				name: "progress-entry-new",
				component: () => import("@/views/NewTaskProgressEntryView.vue"),
			},
			{
				path: "progress-entries/:id",
				name: "progress-entry-detail",
				component: () => import("@/views/TaskProgressEntryDetailView.vue"),
				props: true,
			},
			{
				path: "schedule",
				name: "schedule",
				component: () => import("@/views/ScheduleView.vue"),
			},
			{ path: "sco", name: "sco", component: () => import("@/views/ScoView.vue") },
			{
				path: "sco/new",
				name: "sco-new",
				component: () => import("@/views/NewScoView.vue"),
			},
			{
				path: "sco/:id",
				name: "sco-detail",
				component: () => import("@/views/ScoDetailView.vue"),
				props: true,
			},
			{ path: "boq", name: "boq", component: () => import("@/views/BoqView.vue") },
			{
				path: "boq/:id",
				name: "boq-detail",
				component: () => import("@/views/BoqDetailView.vue"),
				props: true,
			},
			{
				path: "boq/:id/import",
				name: "boq-import",
				component: () => import("@/views/BoqImportView.vue"),
				props: true,
			},
			{
				path: "tenders",
				name: "tenders",
				component: () => import("@/views/TendersListView.vue"),
			},
			{
				path: "tenders/new",
				name: "tender-new",
				component: () => import("@/views/NewTenderView.vue"),
			},
			{
				path: "tenders/:id/print",
				name: "tender-print",
				component: () => import("@/views/TenderPrintView.vue"),
				props: true,
			},
			{
				path: "tenders/:id/edit",
				name: "tender-edit",
				component: () => import("@/views/NewTenderView.vue"),
				props: true,
			},
			{
				path: "tenders/:id",
				name: "tender-detail",
				component: () => import("@/views/TenderDetailView.vue"),
				props: true,
			},
			{
				path: "quotations",
				name: "quotations",
				component: () => import("@/views/QuotationsListView.vue"),
			},
			{
				path: "quotations/new",
				name: "quotation-new",
				component: () => import("@/views/NewQuotationView.vue"),
			},
			{
				path: "quotations/:id/edit",
				name: "quotation-edit",
				component: () => import("@/views/NewQuotationView.vue"),
				props: true,
			},
			{
				path: "quotations/:id/print",
				name: "quotation-print",
				component: () => import("@/views/QuotationPrintView.vue"),
				props: true,
			},
			{
				path: "quotations/:id",
				name: "quotation-detail",
				component: () => import("@/views/QuotationDetailView.vue"),
				props: true,
			},
			{
				path: "rate-master",
				name: "rate-master",
				component: () => import("@/views/RateMasterView.vue"),
			},
			{
				path: "rate-master/:id",
				name: "rate-master-detail",
				component: () => import("@/views/RateMasterView.vue"),
				props: true,
			},
			{
				path: "assembly",
				name: "assembly",
				component: () => import("@/views/AssembliesView.vue"),
			},
			{
				path: "assembly/new",
				name: "assembly-new",
				component: () => import("@/views/NewAssemblyView.vue"),
			},
			{
				path: "assembly/:id",
				name: "assembly-detail",
				component: () => import("@/views/AssemblyDetailView.vue"),
				props: true,
			},
			{
				path: "estimate-template",
				name: "estimate-template",
				component: () => import("@/views/EstimateTemplatesView.vue"),
			},
			{
				path: "estimate-template/new",
				name: "estimate-template-new",
				component: () => import("@/views/NewEstimateTemplateView.vue"),
			},
			{
				path: "estimate-template/:id",
				name: "estimate-template-detail",
				component: () => import("@/views/EstimateTemplateDetailView.vue"),
				props: true,
			},
			{
				path: "payment-term-templates",
				name: "payment-term-templates",
				component: () => import("@/views/PaymentTermTemplatesView.vue"),
			},

			{
				path: "site-execution",
				name: "site-execution",
				meta: { workspace: "site-execution" },
				component: () => import("@/views/workspaces/SiteExecutionWorkspace.vue"),
			},
			{
				path: "project-dashboard",
				name: "project-dashboard",
				component: () => import("@/views/workspaces/ProjectDashboardView.vue"),
			},
			{
				// Insights — ask-a-question reporting. Leadership-gated in the view.
				path: "insights",
				name: "insights",
				component: () => import("@/views/InsightsView.vue"),
			},
			{
				path: "reports/view/:report",
				name: "report-view",
				component: () => import("@/views/ReportView.vue"),
				props: true,
			},
			{
				// Bespoke Site Execution report — its own route so the Workspace Setting tile
				// points at a plain URL rather than a Query Report the flat renderer can't express.
				path: "reports/delay-analysis",
				name: "report-delay-analysis",
				component: () => import("@/views/DelayAnalysisReportView.vue"),
			},
			{
				// Bespoke project cost-control report — Planned/Committed/Actual/Variance per BOQ
				// cost code. Launched from the project overview with ?project=<id>.
				path: "reports/cost-vs-budget",
				name: "report-cost-vs-budget",
				component: () => import("@/views/CostVsBudgetReportView.vue"),
			},
			{
				path: "reports/:slug",
				name: "report-stub",
				component: () => import("@/views/workspaces/ReportStubView.vue"),
				props: true,
			},
			{
				path: "estimation",
				name: "estimation",
				meta: { workspace: "estimation" },
				component: () => import("@/views/workspaces/EstimationWorkspace.vue"),
			},
			{
				path: "sales",
				name: "sales",
				meta: { workspace: "sales" },
				component: () => import("@/views/workspaces/SalesWorkspace.vue"),
			},
			{
				path: "customers",
				name: "customers",
				meta: { cap: "customer" },
				component: () => import("@/views/sales/SalesCustomersView.vue"),
			},
			// Sales › Leads — enquiries that are not customers yet (ERPNext Lead).
			{
				path: "leads",
				name: "leads",
				meta: { cap: "lead" },
				component: () => import("@/views/sales/LeadsView.vue"),
			},
			{
				path: "leads/:id",
				name: "lead-detail",
				meta: { cap: "lead" },
				component: () => import("@/views/sales/LeadDetailView.vue"),
				props: true,
			},
			{
				path: "procurement",
				name: "procurement",
				meta: { workspace: "procurement" },
				component: () => import("@/views/workspaces/ProcurementWorkspace.vue"),
			},
			{
				path: "procurement-dashboard",
				name: "procurement-dashboard",
				component: () => import("@/views/workspaces/ProcurementDashboardView.vue"),
			},
			{
				path: "procurement/material-requests",
				name: "material-requests",
				component: () => import("@/views/procurement/MaterialRequestsListView.vue"),
			},
			{
				path: "procurement/material-requests/new",
				name: "material-request-new",
				component: () => import("@/views/procurement/NewMaterialRequestView.vue"),
			},
			{
				path: "procurement/material-requests/:id",
				name: "material-request-detail",
				component: () => import("@/views/procurement/MaterialRequestDetailView.vue"),
				props: true,
			},
			{
				path: "procurement/material-requests/:id/edit",
				name: "material-request-edit",
				component: () => import("@/views/procurement/NewMaterialRequestView.vue"),
			},
			{
				path: "records/:doctype/new",
				name: "record-new",
				component: () => import("@/views/records/DocTypeRecordFormView.vue"),
				props: true,
			},
			{
				path: "records/:doctype/:name",
				name: "record-edit",
				component: () => import("@/views/records/DocTypeRecordFormView.vue"),
				props: true,
			},
			{
				path: "records/:doctype",
				name: "records-list",
				component: () => import("@/views/records/DocTypeRecordsListView.vue"),
				props: true,
			},
			// Request for Quotation, Supplier Quotation and their comparison.
			{
				path: "procurement/rfqs",
				name: "rfqs",
				component: () => import("@/views/procurement/RfqListView.vue"),
			},
			{
				path: "procurement/rfqs/new",
				name: "rfq-new",
				component: () => import("@/views/procurement/NewRfqView.vue"),
			},
			{
				path: "procurement/rfqs/:id",
				name: "rfq-detail",
				component: () => import("@/views/procurement/RfqDetailView.vue"),
				props: true,
			},
			{
				path: "procurement/rfqs/:id/edit",
				name: "rfq-edit",
				component: () => import("@/views/procurement/NewRfqView.vue"),
			},
			{
				path: "procurement/rfqs/:id/print",
				name: "rfq-print",
				component: () => import("@/views/procurement/RfqPrintView.vue"),
				props: true,
			},
			{
				path: "procurement/supplier-quotations",
				name: "supplier-quotations",
				component: () => import("@/views/procurement/SupplierQuotationsListView.vue"),
			},
			{
				path: "procurement/supplier-quotations/new",
				name: "supplier-quotation-new",
				component: () => import("@/views/procurement/NewSupplierQuotationView.vue"),
			},
			{
				path: "procurement/supplier-quotations/:id",
				name: "supplier-quotation-detail",
				component: () => import("@/views/procurement/SupplierQuotationDetailView.vue"),
				props: true,
			},
			{
				path: "procurement/supplier-quotations/:id/edit",
				name: "supplier-quotation-edit",
				component: () => import("@/views/procurement/NewSupplierQuotationView.vue"),
			},
			// A bespoke report: gated by its Report anchor (GATED_REPORT_ROUTES), like the others.
			{
				path: "procurement/supplier-quotation-comparison",
				name: "supplier-quotation-comparison",
				component: () => import("@/views/procurement/SupplierQuotationComparisonView.vue"),
			},
			{
				path: "procurement/purchase-orders",
				name: "purchase-orders",
				component: () => import("@/views/procurement/PurchaseOrdersListView.vue"),
			},
			{
				path: "procurement/purchase-orders/new",
				name: "purchase-order-new",
				component: () => import("@/views/procurement/NewPurchaseOrderView.vue"),
			},
			{
				path: "procurement/purchase-orders/:id",
				name: "purchase-order-detail",
				component: () => import("@/views/procurement/PurchaseOrderDetailView.vue"),
				props: true,
			},
			{
				path: "procurement/purchase-orders/:id/edit",
				name: "purchase-order-edit",
				component: () => import("@/views/procurement/NewPurchaseOrderView.vue"),
			},
			{
				path: "procurement/purchase-orders/:id/print",
				name: "purchase-order-print",
				component: () => import("@/views/procurement/PurchaseOrderPrintView.vue"),
				props: true,
			},
			{
				// Procurement's own supplier bill list: direct supplier bills only (no subcontractor
				// bills, which live under Subcontract). A row opens the supplier bill screens.
				path: "procurement/supplier-bills",
				name: "procurement-supplier-bills",
				component: () => import("@/views/procurement/SupplierBillsListView.vue"),
			},
			{
				path: "procurement/receipts",
				name: "purchase-receipts",
				component: () => import("@/views/procurement/PurchaseReceiptsListView.vue"),
			},
			{
				path: "procurement/receipts/new",
				name: "purchase-receipt-new",
				component: () => import("@/views/procurement/NewPurchaseReceiptView.vue"),
			},
			{
				path: "procurement/receipts/:id",
				name: "purchase-receipt-detail",
				component: () => import("@/views/procurement/PurchaseReceiptDetailView.vue"),
				props: true,
			},
			{
				path: "procurement/receipts/:id/edit",
				name: "purchase-receipt-edit",
				component: () => import("@/views/procurement/NewPurchaseReceiptView.vue"),
			},
			// The Stock workspace's old addresses (Items and consumption were under Procurement):
			// bookmarks, notifications and saved tiles keep working, each landing on a guarded route.
			{ path: "items", redirect: (to) => ({ path: "/stock/items", query: to.query }) },
			{
				path: "material-consumption",
				redirect: (to) => ({
					path: "/stock/stock-entries",
					query: { ...to.query, purpose: "Material Issue" },
				}),
			},
			{ path: "material-consumption/new", redirect: "/stock/material-issue/new" },
			{
				path: "material-consumption/:id/edit",
				redirect: (to) => `/stock/material-issue/${to.params.id}/edit`,
			},
			{
				path: "material-consumption/:id",
				redirect: (to) => `/stock/material-issue/${to.params.id}`,
			},
			{
				path: "equipment",
				name: "equipment",
				meta: { workspace: "equipment" },
				component: () => import("@/views/workspaces/EquipmentWorkspace.vue"),
			},
			{
				path: "equipment-dashboard",
				name: "equipment-dashboard",
				component: () => import("@/views/workspaces/EquipmentDashboardView.vue"),
			},
			{
				path: "machinery",
				name: "machinery",
				component: () => import("@/views/MachineryListView.vue"),
			},
			{
				path: "machinery/new",
				name: "machinery-new",
				component: () => import("@/views/NewMachineryView.vue"),
			},
			{
				path: "machinery/:id",
				name: "machinery-detail",
				component: () => import("@/views/MachineryDetailView.vue"),
				props: true,
			},
			{
				path: "machinery-usage",
				name: "machinery-usage",
				component: () => import("@/views/MachineryUsageListView.vue"),
			},
			{
				path: "machinery-usage/new",
				name: "machinery-usage-new",
				component: () => import("@/views/NewMachineryUsageView.vue"),
			},
			{
				path: "machinery-usage/:id",
				name: "machinery-usage-detail",
				component: () => import("@/views/MachineryUsageDetailView.vue"),
				props: true,
			},
			{
				path: "subcontract",
				name: "subcontract",
				meta: { workspace: "subcontract" },
				component: () => import("@/views/workspaces/SubcontractWorkspace.vue"),
			},
			{
				path: "subcontract-dashboard",
				name: "subcontract-dashboard",
				component: () => import("@/views/workspaces/SubcontractorDashboardView.vue"),
			},
			{
				path: "subcontractors",
				name: "subcontractors",
				component: () => import("@/views/SubcontractorsListView.vue"),
			},
			{
				path: "subcontractors/new",
				name: "subcontractor-new",
				component: () => import("@/views/NewSubcontractorView.vue"),
			},
			{
				path: "subcontractors/:id",
				name: "subcontractor-detail",
				component: () => import("@/views/SubcontractorDetailView.vue"),
				props: true,
			},
			{
				path: "subcontractor-work-orders",
				name: "subcontractor-work-orders",
				component: () => import("@/views/SubcontractorWorkOrdersListView.vue"),
			},
			{
				path: "subcontractor-work-orders/new",
				name: "subcontractor-work-order-new",
				component: () => import("@/views/NewSubcontractorWorkOrderView.vue"),
			},
			// The Work Order name can carry slashes on imported sites (e.g. CNBC/1069/24/07/2026),
			// so the `id` param must match across "/". The /edit and /print routes come first (their
			// trailing static segment makes them win); the bare detail route is the greedy fallback.
			{
				path: "subcontractor-work-orders/:id(.*)/edit",
				name: "subcontractor-work-order-edit",
				component: () => import("@/views/NewSubcontractorWorkOrderView.vue"),
				props: true,
			},
			{
				path: "subcontractor-work-orders/:id(.*)/print",
				name: "subcontractor-work-order-print",
				component: () => import("@/views/SubcontractorWorkOrderPrintView.vue"),
				props: true,
			},
			{
				path: "subcontractor-work-orders/:id(.*)",
				name: "subcontractor-work-order-detail",
				component: () => import("@/views/SubcontractorWorkOrderDetailView.vue"),
				props: true,
			},
			{
				path: "measurement-books",
				name: "measurement-books",
				component: () => import("@/views/MeasurementBooksListView.vue"),
			},
			{
				path: "measurement-books/new",
				name: "measurement-book-new",
				component: () => import("@/views/NewMeasurementBookView.vue"),
			},
			{
				path: "measurement-books/:id",
				name: "measurement-book-detail",
				component: () => import("@/views/MeasurementBookDetailView.vue"),
				props: true,
			},
			{
				path: "measurement-books/:id/edit",
				name: "measurement-book-edit",
				component: () => import("@/views/NewMeasurementBookView.vue"),
				props: true,
			},
			{
				path: "subcontractor-manpower",
				name: "subcontractor-manpower",
				component: () => import("@/views/SubcontractorManpowerListView.vue"),
			},
			{
				path: "subcontractor-manpower/new",
				name: "subcontractor-manpower-new",
				component: () => import("@/views/NewSubcontractorManpowerView.vue"),
			},
			{
				path: "subcontractor-manpower/:id/edit",
				name: "subcontractor-manpower-edit",
				component: () => import("@/views/NewSubcontractorManpowerView.vue"),
				props: true,
			},
			{
				path: "subcontractor-manpower/:id",
				name: "subcontractor-manpower-detail",
				component: () => import("@/views/SubcontractorManpowerDetailView.vue"),
				props: true,
			},
			{
				path: "subcontract/report/labour-count",
				name: "subcontract-labour-count",
				component: () => import("@/views/SubcontractLabourCountView.vue"),
			},
			{
				path: "subcontractor-bills",
				name: "subcontractor-bills",
				component: () => import("@/views/SubcontractorBillsListView.vue"),
			},
			{
				path: "subcontractor-bills/new",
				name: "subcontractor-bill-new",
				component: () => import("@/views/NewSubcontractorBillView.vue"),
			},
			{
				path: "subcontractor-bills/:id",
				name: "subcontractor-bill-detail",
				component: () => import("@/views/SubcontractorBillDetailView.vue"),
				props: true,
			},
			{
				path: "subcontractor-bills/:id/edit",
				name: "subcontractor-bill-edit",
				component: () => import("@/views/NewSubcontractorBillView.vue"),
				props: true,
			},
			{
				path: "workforce",
				name: "workforce",
				meta: { workspace: "workforce" },
				component: () => import("@/views/workspaces/WorkforceWorkspace.vue"),
			},
			{
				path: "field-employees",
				name: "field-employees",
				component: () => import("@/views/FieldEmployeesListView.vue"),
			},
			{
				path: "field-employees/new",
				name: "field-employee-new",
				component: () => import("@/views/NewFieldEmployeeView.vue"),
			},
			{
				path: "field-employees/:id",
				name: "field-employee-detail",
				component: () => import("@/views/FieldEmployeeDetailView.vue"),
				props: true,
			},
			{
				path: "crews",
				name: "crews",
				component: () => import("@/views/CrewsListView.vue"),
			},
			{
				path: "crews/new",
				name: "crew-new",
				component: () => import("@/views/NewCrewView.vue"),
			},
			{
				path: "crews/:id",
				name: "crew-detail",
				component: () => import("@/views/CrewDetailView.vue"),
				props: true,
			},
			{
				path: "field-attendance",
				name: "field-attendance",
				component: () => import("@/views/FieldAttendanceListView.vue"),
			},
			{
				path: "field-attendance/new",
				name: "field-attendance-new",
				component: () => import("@/views/NewFieldAttendanceView.vue"),
			},
			{
				path: "field-attendance/:id",
				name: "field-attendance-detail",
				component: () => import("@/views/FieldAttendanceDetailView.vue"),
				props: true,
			},
			{
				path: "labour-attendance",
				name: "labour-attendance",
				component: () => import("@/views/LabourAttendanceListView.vue"),
			},
			{
				path: "overtime-attendance",
				name: "overtime-attendance",
				component: () => import("@/views/OvertimeAttendanceListView.vue"),
			},
			{
				path: "timesheets",
				name: "timesheets",
				component: () => import("@/views/TimesheetsListView.vue"),
			},
			{
				path: "timesheets/new",
				name: "timesheet-new",
				component: () => import("@/views/NewTimesheetView.vue"),
			},
			{
				path: "timesheets/import",
				name: "timesheet-import",
				component: () => import("@/views/TimesheetImportView.vue"),
			},
			{
				path: "timesheets/:id",
				name: "timesheet-detail",
				component: () => import("@/views/TimesheetDetailView.vue"),
				props: true,
			},
			{
				path: "timesheets/:id/edit",
				name: "timesheet-edit",
				component: () => import("@/views/NewTimesheetView.vue"),
			},
			{
				path: "workforce-dashboard",
				name: "workforce-dashboard",
				component: () => import("@/views/workspaces/WorkforceDashboardView.vue"),
			},
			{
				path: "workforce/attendance-summary",
				name: "attendance-summary",
				component: () => import("@/views/workforce/AttendanceSummaryReport.vue"),
			},
			{
				path: "workforce/labour-cost-summary",
				name: "labour-cost-summary",
				component: () => import("@/views/workforce/LabourCostSummaryReport.vue"),
			},
			// "Labour cost from timesheets" was folded into Labour Cost Summary (Captured as Timesheet).
			{ path: "workforce/timesheet-cost", redirect: "/workforce/labour-cost-summary" },
			{
				path: "scope-change",
				name: "scope-change",
				component: () => import("@/views/PlaceholderView.vue"),
				props: {
					title: "Scope Change",
					icon: "🔁",
					desc: "Scope change orders live under Site Execution.",
					links: [
						{
							label: "Site Execution",
							to: "/site-execution",
							icon: "🏗️",
							desc: "Go to the workspace where SCOs now live",
						},
						{
							label: "Scope Change Orders",
							to: "/sco",
							icon: "🔁",
							desc: "Direct link to the SCO register",
						},
					],
				},
			},
			{
				path: "project-finance",
				name: "project-finance",
				meta: { workspace: "project-finance" },
				component: () => import("@/views/workspaces/ProjectFinanceWorkspace.vue"),
			},
			{
				path: "project-finance/petty-cash",
				name: "petty-cash",
				component: () => import("@/views/finance/FinancePettyCashPanel.vue"),
			},
			{
				// Claims to the client (Progress Claim / RA Bill / Payment Application).
				path: "client-bills",
				name: "client-bills",
				component: () => import("@/views/finance/ClientBillsListView.vue"),
			},
			{
				path: "client-bills/:id",
				name: "client-bill",
				component: () => import("@/views/finance/ClientBillDetailView.vue"),
				props: true,
			},
			{
				path: "client-bills/:id/print",
				name: "client-bill-print",
				component: () => import("@/views/finance/ClientBillPrintView.vue"),
				props: true,
			},
			{
				path: "project-finance/invoices/new",
				name: "finance-invoice-new",
				component: () => import("@/views/finance/FinanceInvoiceFormView.vue"),
			},
			{
				path: "project-finance/invoices/:id/edit",
				name: "finance-invoice-edit",
				component: () => import("@/views/finance/FinanceInvoiceFormView.vue"),
				props: true,
			},
			{
				path: "project-finance/invoices/:id",
				name: "finance-invoice",
				component: () => import("@/views/finance/FinanceInvoiceDetailView.vue"),
				props: true,
			},
			{
				path: "project-finance/invoices/:id/print",
				name: "finance-invoice-print",
				component: () => import("@/views/finance/FinanceInvoicePrintView.vue"),
				props: true,
			},
			{
				path: "project-finance/supplier-bills/new",
				name: "finance-supplier-bill-new",
				component: () => import("@/views/finance/FinanceSupplierBillFormView.vue"),
			},
			{
				path: "project-finance/supplier-bills/:id/edit",
				name: "finance-supplier-bill-edit",
				component: () => import("@/views/finance/FinanceSupplierBillFormView.vue"),
				props: true,
			},
			{
				path: "project-finance/supplier-bills/:id",
				name: "finance-supplier-bill",
				component: () => import("@/views/finance/FinanceSupplierBillDetailView.vue"),
				props: true,
			},
			{
				path: "procurement/report/consumption-by-cost-code",
				redirect: (to) => ({
					path: "/stock/report/consumption-by-cost-code",
					query: to.query,
				}),
			},
			{
				path: "procurement/report/:slug",
				name: "procurement-report",
				component: () => import("@/views/procurement/reports/ProcurementReportView.vue"),
				props: true,
			},
			{
				path: "project-finance/report/:slug",
				name: "finance-report",
				component: () => import("@/views/finance/FinanceReportPageView.vue"),
				props: true,
			},
			{
				path: "project-finance/:section",
				name: "finance-section",
				component: () => import("@/views/finance/FinancePageView.vue"),
				props: true,
			},

			// The Stock workspace (prototype S480/S481): every stock movement by purpose, the Item,
			// Item Group and Warehouse masters, and the stock reports.
			// The generic landing page of a workspace with no page of its own (one an installed app
			// adds): its shortcuts, records, reports and the workspace slots (SDK 1.13).
			{
				path: "workspaces/:slug",
				name: "workspace",
				meta: { workspaceParam: "slug" },
				component: () => import("@/views/workspaces/GenericWorkspaceView.vue"),
				props: true,
			},
			{
				path: "stock",
				name: "stock",
				meta: { workspace: "stock" },
				component: () => import("@/views/workspaces/StockWorkspace.vue"),
			},
			{
				path: "stock-dashboard",
				name: "stock-dashboard",
				meta: { workspace: "stock" },
				component: () => import("@/views/workspaces/StockDashboardView.vue"),
			},
			{
				path: "stock/stock-entries",
				name: "stock-entries",
				component: () => import("@/views/stock/StockEntriesListView.vue"),
			},
			// `new` must stay above `:id`, or it is read as a record id.
			{
				path: "stock/stock-entries/new",
				name: "stock-entry-new",
				component: () => import("@/views/stock/NewStockEntryView.vue"),
			},
			{
				path: "stock/stock-entries/:id/edit",
				name: "stock-entry-edit",
				component: () => import("@/views/stock/NewStockEntryView.vue"),
				props: true,
			},
			{
				path: "stock/stock-entries/:id",
				name: "stock-entry-detail",
				component: () => import("@/views/stock/StockEntryDetailView.vue"),
				props: true,
			},
			// A Material Issue (site consumption) keeps its own form and detail.
			{
				path: "stock/material-issue/new",
				name: "material-consumption-new",
				component: () => import("@/views/NewConsumptionView.vue"),
			},
			{
				path: "stock/material-issue/:id/edit",
				name: "material-consumption-edit",
				component: () => import("@/views/NewConsumptionView.vue"),
				props: true,
			},
			{
				path: "stock/material-issue/:id",
				name: "material-consumption-detail",
				component: () => import("@/views/ConsumptionDetailView.vue"),
				props: true,
			},
			{
				path: "stock/items",
				name: "items",
				component: () => import("@/views/ItemsListView.vue"),
			},
			{
				path: "stock/warehouses",
				name: "warehouses",
				component: () => import("@/views/stock/WarehousesView.vue"),
			},
			{
				path: "stock/item-groups",
				name: "item-groups",
				component: () => import("@/views/stock/ItemGroupsView.vue"),
			},
			{
				path: "stock/item-groups/:id",
				name: "item-group-detail",
				component: () => import("@/views/stock/ItemGroupDetailView.vue"),
				props: true,
			},
			// The Stock Ledger is its own screen; before :slug, which would take it.
			{
				path: "stock/report/stock-ledger",
				name: "stock-ledger",
				component: () => import("@/views/stock/StockLedgerView.vue"),
			},
			// Reports offered on Stock as well as Procurement open at the Stock address here.
			// Only those: any other slug goes to its Procurement address, where its own gate applies.
			{
				path: "stock/report/:slug",
				name: "stock-report",
				component: () => import("@/views/procurement/reports/ProcurementReportView.vue"),
				props: true,
				beforeEnter: (to) =>
					STOCK_REPORT_SLUGS.includes(to.params.slug)
						? true
						: { path: `/procurement/report/${to.params.slug}`, query: to.query },
			},

			{
				path: "subcontractor",
				name: "subcontractor",
				component: () => import("@/views/PlaceholderView.vue"),
				props: {
					title: "Subcontractor",
					icon: "🤝",
					desc: "Vendors, RA Bills, retention, payments.",
				},
			},
			{
				path: "labour",
				name: "labour",
				component: () => import("@/views/PlaceholderView.vue"),
				props: { title: "Labour", icon: "👷", desc: "Attendance and overtime." },
			},
			{
				path: "financials",
				name: "financials",
				component: () => import("@/views/PlaceholderView.vue"),
				props: {
					title: "Financials",
					icon: "💵",
					desc: "Petty cash, cost summary, variance reports.",
				},
			},
			{
				path: "reports",
				name: "reports",
				component: () => import("@/views/PlaceholderView.vue"),
				props: { title: "Reports", icon: "📑", desc: "Project intelligence reports." },
			},

			{
				path: "settings",
				name: "settings",
				component: () => import("@/views/settings/SettingsHubView.vue"),
			},
			{
				path: "settings/companies",
				name: "settings-companies",
				component: () => import("@/views/settings/CompaniesView.vue"),
			},
			{
				path: "settings/companies/new",
				name: "settings-company-new",
				component: () => import("@/views/settings/NewCompanyView.vue"),
			},
			{
				path: "settings/companies/:id",
				name: "settings-company-detail",
				component: () => import("@/views/settings/CompanyDetailView.vue"),
				props: true,
			},
			{
				path: "settings/users",
				name: "settings-users",
				component: () => import("@/views/settings/UsersView.vue"),
			},
			{
				path: "settings/users/new",
				name: "settings-user-new",
				component: () => import("@/views/settings/NewUserView.vue"),
			},
			{
				// A settings page that is a Single DocType (an installed app's, declared in hooks.py).
				path: "settings/doc/:doctype",
				name: "settings-doc",
				component: () => import("@/views/settings/SettingsDocView.vue"),
				props: true,
				meta: { requiresAdmin: true },
			},
			{
				path: "settings/core",
				name: "settings-core",
				component: () => import("@/views/settings/CoreSettingsView.vue"),
			},
			{
				path: "settings/app-icon-diagnostics",
				name: "settings-app-icon-diagnostics",
				component: () => import("@/views/settings/AppIconDiagnosticsView.vue"),
			},
			{
				path: "settings/project",
				name: "settings-project",
				component: () => import("@/views/settings/ProjectSettingsView.vue"),
			},
			{
				path: "settings/finance-accounts",
				name: "settings-finance-accounts",
				component: () => import("@/views/settings/FinanceAccountsView.vue"),
			},
			{
				// Access is enforced in the view + backend (full-access roles manage; the rest get
				// select-only and see a no-access message), so no requiresAdmin gate here.
				path: "settings/terms",
				name: "settings-terms",
				component: () => import("@/views/settings/TermsSettingsView.vue"),
			},
			{
				path: "settings/workspaces",
				name: "settings-workspaces",
				component: () => import("@/views/settings/WorkspaceSettingsView.vue"),
				meta: { requiresAdmin: true },
			},
			// Legacy redirect — Site Execution Settings became the tabbed Workspace Setting.
			{
				path: "settings/site-execution",
				redirect: "/settings/workspaces",
			},
			{
				path: "settings/project-categories",
				name: "settings-project-categories",
				component: () => import("@/views/settings/ProjectCategoriesView.vue"),
				meta: { requiresAdmin: true },
			},
			{
				path: "settings/project-categories/new",
				name: "settings-project-category-new",
				component: () => import("@/views/settings/NewProjectCategoryView.vue"),
				meta: { requiresAdmin: true },
			},
			{
				path: "settings/project-categories/:id",
				name: "settings-project-category-detail",
				component: () => import("@/views/settings/ProjectCategoryDetailView.vue"),
				meta: { requiresAdmin: true },
				props: true,
			},
			{
				path: "settings/project-categories/:id/template",
				name: "settings-project-category-template",
				component: () => import("@/views/settings/ProjectTemplateEditorView.vue"),
				meta: { requiresAdmin: true },
				props: true,
			},
			{
				path: "settings/personas",
				name: "settings-personas",
				component: () => import("@/views/settings/PersonasView.vue"),
				meta: { requiresAdmin: true },
			},
			{
				path: "settings/personas/new",
				name: "settings-persona-new",
				component: () => import("@/views/settings/NewPersonaView.vue"),
				meta: { requiresAdmin: true },
			},
			{
				path: "settings/personas/:id",
				name: "settings-persona-detail",
				component: () => import("@/views/settings/PersonaDetailView.vue"),
				meta: { requiresAdmin: true },
				props: true,
			},
		],
	},
	// To-dos run in their own thin, full-width shell (no desk sidebar) — prototype S365/S393.
	// URLs stay /todo and /todo/:id so the top-nav slot and notification links still resolve.
	{
		path: "/todo",
		component: () => import("@/layouts/TodoShell.vue"),
		children: [
			{ path: "", name: "todo", component: () => import("@/views/TodosView.vue") },
			{
				path: ":id",
				name: "todo-detail",
				component: () => import("@/views/TodoDetailView.vue"),
				props: true,
			},
		],
	},
	{
		path: "/forbidden",
		name: "forbidden",
		component: () => import("@/views/AccessDeniedView.vue"),
		props: (route) => ({
			reason: route.query.reason || "missing_role",
			target: route.query.target || "/home",
		}),
	},
	// A component, not a redirect, so the mistyped URL stays visible.
	{
		path: "/:pathMatch(.*)*",
		name: "not-found",
		component: () => import("@/views/NotFoundView.vue"),
	},
];

// Resource-cap gating for DEEP LINKS. Maps a route name to the resource key
// (permissions/resource_map.py) whose backend caps gate it. The action is inferred
// from the route's intent — `*-new` needs create, `*-edit` needs edit, everything
// else needs read — so a create/edit form opened by URL without permission redirects
// away instead of rendering a form the backend would refuse to save. This closes the
// last gap: list/detail entry points are already hidden by usePermissions, but the
// forms themselves were reachable by hand-typed URL. Backend perms remain the real
// gate; this is a UX guard, not enforcement. Report pages / generic record browser
// (record-*) are intentionally omitted — they aren't statically mappable to one key.
const ROUTE_CAPS = {
	// Site execution
	projects: "project",
	"project-new": "project",
	"project-detail": "project",
	"project-progress-report": "project",
	"project-site-dashboard": "project",
	"work-packages": "workPackage",
	"wp-new": "workPackage",
	"wp-detail": "workPackage",
	tasks: "task",
	"task-new": "task",
	"task-detail": "task",
	"stage-plannings": "stagePlanning",
	"stage-planning-new": "stagePlanning",
	"stage-planning-detail": "stagePlanning",
	"stage-planning-review": "stagePlanning",
	"progress-entries": "taskProgressEntry",
	"progress-entry-new": "taskProgressEntry",
	"progress-entry-detail": "taskProgressEntry",
	sco: "sco",
	"sco-new": "sco",
	"sco-detail": "sco",
	// Estimation
	boq: "boq",
	"boq-detail": "boq",
	"boq-import": "boq",
	"rate-master": "rateMaster",
	"rate-master-detail": "rateMaster",
	assembly: "assembly",
	"assembly-new": "assembly",
	"assembly-detail": "assembly",
	"estimate-template": "estimateTemplate",
	"estimate-template-new": "estimateTemplate",
	"estimate-template-detail": "estimateTemplate",
	// Procurement
	"material-requests": "materialRequest",
	"material-request-new": "materialRequest",
	"material-request-detail": "materialRequest",
	"material-request-edit": "materialRequest",
	rfqs: "rfq",
	"rfq-new": "rfq",
	"rfq-detail": "rfq",
	"rfq-edit": "rfq",
	"rfq-print": "rfq",
	"supplier-quotations": "supplierQuotation",
	"supplier-quotation-new": "supplierQuotation",
	"supplier-quotation-detail": "supplierQuotation",
	"supplier-quotation-edit": "supplierQuotation",
	"supplier-quotation-comparison": "supplierQuotation",
	"purchase-orders": "purchaseOrder",
	"purchase-order-new": "purchaseOrder",
	"purchase-order-detail": "purchaseOrder",
	"purchase-order-edit": "purchaseOrder",
	"purchase-order-print": "purchaseOrder",
	"procurement-supplier-bills": "supplierBill",
	"purchase-receipts": "purchaseReceipt",
	"purchase-receipt-new": "purchaseReceipt",
	"purchase-receipt-detail": "purchaseReceipt",
	"purchase-receipt-edit": "purchaseReceipt",
	items: "item",
	"material-consumption-new": "materialConsumption",
	"material-consumption-edit": "materialConsumption",
	"material-consumption-detail": "materialConsumption",
	"stock-entries": "stockEntry",
	"stock-entry-new": "stockEntry",
	"stock-entry-edit": "stockEntry",
	"stock-entry-detail": "stockEntry",
	warehouses: "warehouse",
	"item-groups": "itemGroup",
	"item-group-detail": "itemGroup",
	// Equipment
	machinery: "machinery",
	"machinery-new": "machinery",
	"machinery-detail": "machinery",
	"machinery-usage": "machineryUsage",
	"machinery-usage-new": "machineryUsage",
	"machinery-usage-detail": "machineryUsage",
	// Subcontract
	subcontractors: "subcontractor",
	"subcontractor-new": "subcontractor",
	"subcontractor-detail": "subcontractor",
	"subcontractor-work-orders": "subcontractorWorkOrder",
	"subcontractor-work-order-new": "subcontractorWorkOrder",
	"subcontractor-work-order-detail": "subcontractorWorkOrder",
	"subcontractor-work-order-edit": "subcontractorWorkOrder",
	"subcontractor-work-order-print": "subcontractorWorkOrder",
	"measurement-books": "measurementBook",
	"measurement-book-new": "measurementBook",
	"measurement-book-detail": "measurementBook",
	"measurement-book-edit": "measurementBook",
	"subcontractor-manpower": "subcontractorManpower",
	"subcontractor-manpower-new": "subcontractorManpower",
	"subcontractor-manpower-detail": "subcontractorManpower",
	"subcontractor-manpower-edit": "subcontractorManpower",
	"subcontractor-bills": "subcontractorBill",
	"subcontractor-bill-new": "subcontractorBill",
	"subcontractor-bill-detail": "subcontractorBill",
	"subcontractor-bill-edit": "subcontractorBill",
	// Workforce
	"field-employees": "fieldEmployee",
	"field-employee-new": "fieldEmployee",
	"field-employee-detail": "fieldEmployee",
	crews: "crew",
	"crew-new": "crew",
	"crew-detail": "crew",
	"field-attendance": "fieldAttendance",
	"field-attendance-new": "fieldAttendance",
	"field-attendance-detail": "fieldAttendance",
	"labour-attendance": "fieldAttendance",
	"overtime-attendance": "fieldAttendance",
	"attendance-summary": "fieldAttendance",
	"labour-cost-summary": "fieldAttendance",
	"workforce-dashboard": "fieldAttendance",
	timesheets: "fieldAttendance",
	"timesheet-new": "fieldAttendance",
	"timesheet-import": "fieldAttendance",
	"timesheet-detail": "fieldAttendance",
	"timesheet-edit": "fieldAttendance",
	customers: "customer",
	leads: "lead",
	"lead-detail": "lead",
	// Project Finance (invoices → Sales Invoice, supplier bills → Purchase Invoice)
	"client-bills": "clientBill",
	"client-bill": "clientBill",
	"client-bill-print": "clientBill",
	"finance-invoice-new": "salesInvoice",
	"finance-invoice-edit": "salesInvoice",
	"finance-invoice": "salesInvoice",
	"finance-invoice-print": "salesInvoice",
	"finance-supplier-bill-new": "supplierBill",
	"finance-supplier-bill-edit": "supplierBill",
	"finance-supplier-bill": "supplierBill",
	"petty-cash": "pettyCash",
};

// The generic records browser routes and the has_permission ptype each one needs. The
// DocType is a route param (dynamic), so unlike ROUTE_CAPS these resolve against the
// backend at navigation time via get_doctype_permissions rather than the static payload.
const GENERIC_RECORD_CAPS = {
	"records-list": "read",
	"record-new": "create",
	"record-edit": "write",
};

// Infer the capability a route needs from its name: `*-new` → create, `*-edit` → edit,
// everything else → read. Keeps ROUTE_CAPS a flat name→key map instead of repeating the
// action on every entry.
function inferCapAction(name = "") {
	if (name.endsWith("-new")) return "create";
	if (name.endsWith("-edit")) return "edit";
	return "read";
}

const router = createRouter({
	history: createWebHistory(APP_ROUTE),
	// Every named lazy route resolves through the extension view registry (sdk.views).
	routes: instrumentRoutes(routes),
	// A page with `meta.keepScroll` stays where it is when only its query changes (a tab, a
	// filter); it moves itself when it needs to.
	scrollBehavior(to, from) {
		return to.meta.keepScroll && to.path === from.path ? false : { top: 0 };
	},
});

// Custom-UI report routes whose access is anchored on a backend Report record — mirrors
// buildsuite_core.report_access.ROUTE_TO_REPORT. The access context's `reportRoutes` is the
// permitted subset for the current user; a route here that isn't in it is denied on deep link.
// Keep in sync with report_access._REPORT_ANCHORS.
const GATED_REPORT_ROUTES = new Set([
	"/project-finance/report/pnl",
	"/project-finance/report/aged",
	"/project-finance/report/position",
	"/project-finance/report/expenses",
	"/project-finance/report/cashbank",
	"/project-finance/report/petty",
	"/procurement/report/requests-to-order",
	"/procurement/report/delivery-followup",
	"/procurement/report/site-stock",
	"/procurement/report/rate-check",
	"/procurement/supplier-quotation-comparison",
	"/procurement/report/purchase-register",
	"/procurement/report/consumption-by-cost-code",
	"/stock/report/site-stock",
	"/stock/report/consumption-by-cost-code",
	"/stock/report/stock-ledger",
	"/stock-dashboard",
	"/labour-attendance",
	"/overtime-attendance",
	"/workforce/attendance-summary",
	"/workforce/labour-cost-summary",
	"/subcontract/report/labour-count",
	"/reports/delay-analysis",
]);

// The synchronous per-route guards: where to send someone who may not open `to`, or null.
// These consume the store getters that everything else flows through, so they gate on backend
// truth (workspace visibility / admin role / resource caps / report anchors) — a hidden route's
// DEEP LINK is blocked, not just its sidebar entry. The side panel asks the same question through
// canOpenRoute (router/access.js), so a menu item shows exactly when its place opens.
function routeRedirect(to, access, dataStore) {
	// A workspace whose route has no page in the app (an installed app's record) opens the
	// generic workspace page.
	if (to.name === "not-found") {
		const slug = workspaceWithoutPage(to.path, dataStore);
		if (slug) return { name: "workspace", params: { slug } };
	}
	// Workspace deep-link: block a workspace route (meta.workspace = slug, or the route param
	// meta.workspaceParam names) the user can't see. Fail-open if the visible list hasn't
	// populated yet (mid-boot), so a legitimate user is never false-denied. A new workspace route
	// just declares its own meta.workspace.
	const workspace =
		to.meta?.workspace || (to.meta?.workspaceParam && to.params?.[to.meta.workspaceParam]);
	if (workspace) {
		const visible = dataStore.visibleWorkspaces;
		if (visible.length && !visible.includes(workspace)) return { path: "/" };
		// The generic page of a workspace that has a page of its own opens that page.
		if (to.name === "workspace") {
			const own = dataStore.workspaceInfo(workspace)?.to;
			if (own && own !== to.path && router.resolve(own).name !== "not-found")
				return { path: own };
		}
		// An installed app replaced this workspace's landing page (buildsuite_workspace_overrides):
		// its own landing route opens the app's page instead (its other pages are unaffected).
		const info = dataStore.workspaceInfo(workspace);
		if (info?.routeOverridden && to.path === info.defaultRoute && info.to !== to.path)
			return { path: info.to };
	}

	// Admin-only routes (declared via meta). Mirrors the redirect the settings views already do.
	if (to.meta?.requiresBSA && !dataStore.isBSA) return { path: "/settings" };
	if (to.meta?.requiresAdmin && !dataStore.isAdmin) return { path: "/settings" };
	// The Director, the Project Manager and the admins (api/site_dashboard checks the same roles).
	if (to.meta?.requiresLeadership && !dataStore.isLeadership) return { path: "/" };

	// Resource-cap deep links — block a form/screen for a resource the user lacks the matching
	// cap on. The resource key comes from an explicit `meta.cap` or the ROUTE_CAPS name map;
	// the action is `meta.capAction` or inferred from the route (`*-new` create / `*-edit` edit
	// / else read). Mirrors the affordance usePermissions already hides, so a hand-typed
	// `.../new` URL redirects instead of opening a form the backend would reject on save.
	const capResource = to.meta?.cap || ROUTE_CAPS[to.name];
	// Fail-open if the caps payload hasn't populated yet (mid-boot), so a legitimate user is
	// never bounced before their permissions are known — same philosophy as the workspace guard.
	const capsReady = Object.keys(access?.resourcePermissions || {}).length > 0;
	if (capResource && capsReady) {
		const action = to.meta?.capAction || inferCapAction(to.name);
		const { canRead, canCreate, canEdit } = usePermissions();
		const allowedCap =
			action === "create"
				? canCreate(capResource)
				: action === "edit"
				? canEdit(capResource)
				: canRead(capResource);
		if (!allowedCap) return { path: "/" };
	}

	// Bespoke report deep-link — a custom-UI report route is gated by its backend Report anchor
	// (buildsuite_core.report_access). Block it unless the access context lists it as permitted;
	// mirrors the workspace-tile gate, so a hand-typed report URL is denied the same way.
	if (GATED_REPORT_ROUTES.has(to.path) && !(access?.reportRoutes || []).includes(to.path)) {
		return { path: "/" };
	}
	return null;
}

// The slug of the visible workspace whose route is `path`, when the app has no page there.
function workspaceWithoutPage(path, dataStore) {
	const clean = String(path || "").replace(/\/+$/, "");
	return (
		dataStore.workspaces.find((w) => w.to && w.to.replace(/\/+$/, "") === clean)?.slug || null
	);
}

// canOpenRoute(to) for the side panel: an unknown path (only the catch-all matches) does not open,
// unless it is a workspace's route, which opens the generic workspace page.
setRouteCheck((to) => {
	const resolved = router.resolve(to);
	if (!resolved.matched.length) return false;
	if (resolved.name === "not-found")
		return !!workspaceWithoutPage(resolved.path, useDataStore());
	return !routeRedirect(resolved, useSessionStore().access, useDataStore());
});

// The progress bar first, so it starts before the guards below wait on the server.
installRouteProgress(router);

router.beforeEach(async (to) => {
	const unprotected = new Set(["forbidden"]);
	if (unprotected.has(to.name)) return true;

	const sessionStore = useSessionStore();
	const access = await sessionStore.ensureAccess({ force: false });

	if (!sessionStore.authenticated) {
		window.location.assign(getLoginUrl(to.fullPath));
		return false;
	}

	if (!access?.allowed) {
		return {
			name: "forbidden",
			query: {
				reason: access?.reason || "missing_role",
				target: to.fullPath,
			},
		};
	}

	// ----- Per-route permission guards (beyond the app-level `allowed` gate above) -----
	const dataStore = useDataStore();
	dataStore.hydrate(); // idempotent; ensures the store is populated
	const redirect = routeRedirect(to, access, dataStore);
	if (redirect) return redirect;

	// Generic records browser (/records/:doctype/*) — the DocType is dynamic, so its cap
	// isn't in the static resourcePermissions payload. Resolve it live from the backend
	// (allow-list + frappe.has_permission): the list needs read, `new` needs create, `edit`
	// needs write. A definitive `false` redirects; a thrown error (not allow-listed, or a
	// transient failure) defers to the view, which re-checks and shows an inline "not
	// available here" state — and the backend still enforces read/write regardless.
	const genericNeed = GENERIC_RECORD_CAPS[to.name];
	if (genericNeed && to.params?.doctype) {
		try {
			const p = await getDoctypePermissions(to.params.doctype);
			if (p && p[genericNeed] === false) return { path: "/" };
		} catch {
			// non-allow-listed / perm error / network — the view handles it, backend enforces.
		}
	}

	return true;
});

// Set a distinct browser title per route. A view may further refine it (e.g. to a
// record name) via usePageTitle once its data loads.
// A route's page title (untranslated), or "" when it has none.
export function pageTitleFor(to) {
	const entry = PAGE_TITLES[to.name] ?? to.meta?.title;
	return (typeof entry === "function" ? entry(to) : entry) || "";
}

router.afterEach((to) => {
	const label = pageTitleFor(to);
	document.title = label ? `${__(label)} · ${APP_TITLE}` : APP_TITLE;
});

export default router;

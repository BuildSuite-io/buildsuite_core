// The side panel's groups (prototype V3, S479): a short leading group a new person needs, then
// every BuildSuite workspace folded into one "Workspaces" group, then the optional ERPNext group.
// A pure function of what it is given, so DeskShell stays a template and the rules live here.
//
//   main        My Work (10), Review (20), [extension items], Insights (40)   fixed, title "BuildSuite"
//               (an extension may rename it: sdk.nav.setGroupTitle("main", "Park"))
//   workspaces  Core's workspaces (backend registry order), then extension items
//               collapsible: closed by default, the choice kept per person
//   erpnext     the inherited ERPNext workspaces, when the site turns them on   collapsible
//
// Every item is { key, slug, icon?, name, to | href, external?, hint?, badge? }.

export const MY_WORK_ORDER = 10;
export const REVIEW_ORDER = 20;
export const INSIGHTS_ORDER = 40;

// Access-level hint pills (CLAUDE.md §12.3), shown beside a workspace the role can only partly use.
export const ACCESS_HINTS = {
	read: { label: "R", title: "Read-only access" },
	approve: { label: "A", title: "Approve-only access" },
	"create-own": { label: "C", title: "Create own work only" },
	"self-service": { label: "SS", title: "Self-service only" },
	"team-only": { label: "T", title: "Team-only (direct reports)" },
	"pay-only": { label: "P", title: "Pay-only view" },
	"mr-only": { label: "MR", title: "Material-request raise only" },
};

function byOrder(a, b) {
	return (a.order ?? 0) - (b.order ?? 0);
}

/**
 * @param {object} p
 * @param {Array}  p.workspaces      store.workspaces: the role-filtered backend registry
 * @param {boolean} p.isLeadership   shows Insights
 * @param {boolean} p.showErpnextNav the site-wide ERPNext nav toggle
 * @param {number} p.openTodoCount   the My Work badge
 * @param {number} p.reviewCount     the Review badge: decisions waiting on me
 * @param {Array}  p.extensionItems  sdk.nav items already filtered to the ones this user may see,
 *                                   each with its badge resolved to a number
 * @param {string|null} p.mainTitle  an extension's title for the leading group
 * @param {(slug: string) => string} p.deskWorkspaceUrl  the real ERPNext desk URL for a slug
 */
export function buildNavGroups({
	workspaces = [],
	isLeadership = false,
	showErpnextNav = false,
	openTodoCount = 0,
	reviewCount = 0,
	extensionItems = [],
	mainTitle = null,
	deskWorkspaceUrl = (slug) => slug,
}) {
	const fromExtension = (n) => ({
		key: n.id,
		slug: n.key,
		icon: n.icon,
		name: n.label,
		to: n.to,
		order: n.order,
		hint: null,
		badge: n.badge || null,
		extension: n.extension,
	});

	// Leading group. My Work is Core's Home (/home), renamed and given the open to-do count.
	const main = [
		{
			key: "home",
			slug: "my-work",
			icon: "sun",
			name: "My Work",
			to: "/home",
			order: MY_WORK_ORDER,
			hint: null,
			badge: openTodoCount || null,
		},
		// Review: every decision waiting on me, and (for anyone) what I sent and who has it now.
		{
			key: "review",
			slug: "review",
			icon: "inbox",
			name: "Review",
			to: "/review",
			order: REVIEW_ORDER,
			hint: null,
			badge: reviewCount || null,
		},
	];
	// Insights — ask-a-question reporting, leadership only (Director / PM / Administrator). A
	// standalone feature, not a workspace, so it is pinned here, not driven by the workspace matrix.
	if (isLeadership) {
		main.push({
			key: "insights",
			slug: "insights",
			icon: "chart-bar",
			name: "Insights",
			to: "/insights",
			order: INSIGHTS_ORDER,
			hint: null,
			badge: null,
		});
	}
	main.push(...extensionItems.filter((n) => n.group === "main").map(fromExtension));
	main.sort(byOrder);

	// store.workspaces is the backend registry list — role-filtered, ordered (sort_order) and
	// carrying its own metadata, so a new BuildSuite Workspace record flows in with no frontend edit.
	const buildsuite = [];
	const erpnext = [];
	for (const ws of workspaces) {
		const hint = ws.access && ws.access !== "full" ? ACCESS_HINTS[ws.access] || null : null;
		const item = {
			key: ws.slug,
			slug: ws.slug,
			icon: null,
			name: ws.name,
			to: ws.to,
			hint,
			badge: null,
		};
		if (ws.group === "erpnext" && !ws.routeOverridden) {
			// The SPA doesn't reimplement Accounting / Buying / Stock / Assets / HR: these rows open
			// the real ERPNext desk workspace (full-page nav), not an SPA route.
			erpnext.push({ ...item, external: true, href: deskWorkspaceUrl(ws.slug) });
		} else {
			buildsuite.push(item);
		}
	}
	buildsuite.push(
		...extensionItems
			.filter((n) => n.group === "workspaces")
			.sort(byOrder)
			.map(fromExtension)
	);

	const groups = [
		{
			key: "main",
			title: mainTitle || "BuildSuite",
			muted: false,
			collapsible: false,
			topSeparator: false,
			items: main,
		},
	];
	if (buildsuite.length) {
		groups.push({
			key: "workspaces",
			title: "Workspaces",
			muted: false,
			// Closed by default: a new person sees the short leading group, not every module.
			collapsible: true,
			topSeparator: true,
			items: buildsuite,
		});
	}
	// Shown only when the site-wide Workspace Setting toggle is on (default off). The inherited
	// ERPNext workspaces still exist; this just hides their nav.
	if (erpnext.length && showErpnextNav) {
		groups.push({
			key: "erpnext",
			title: "ERPNext",
			muted: true,
			// Collapsible, closed by default — the inherited workspaces are occasional-use.
			collapsible: true,
			topSeparator: true,
			items: erpnext,
		});
	}
	return groups;
}

/** True when `path` is the item's place or inside it (a collapsed group with the current page
 *  in it would hide where you are, so the active route opens it). */
export function itemIsActive(item, path) {
	if (!item.to || item.external) return false;
	const to = item.to.replace(/\/+$/, "") || "/";
	return path === to || path.startsWith(to + "/");
}

// Whether a route would open for the current user, without navigating to it: the router's own
// synchronous guards (workspace visibility, admin-only, resource caps, gated reports). The side
// panel uses it so a menu item shows only when its place opens, with the same rules as a deep link.
//
// The router installs the check (router/index.js), which keeps this module free of the router's
// imports: anything can ask, nothing here imports the views.

let check = null;

export function setRouteCheck(fn) {
	check = fn;
}

/** True when `to` (a path or route location) would open. Unknown until the router has installed
 *  its check, and on any failure, it answers true: the router still guards the navigation. */
export function canOpenRoute(to) {
	if (!check) return true;
	try {
		return check(to) !== false;
	} catch (error) {
		console.warn("[buildsuite] route check failed", error);
		return true;
	}
}

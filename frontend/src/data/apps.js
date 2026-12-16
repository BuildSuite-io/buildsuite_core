// The other apps on the BuildSuite platform, listed in the app switcher at the top of the
// sidebar (prototype src/data/apps.js). An app is a product with its own page; a module is a
// workspace inside this one and is not listed here. The current app (BuildSuite, /core) is left
// out: the header above the switcher already names it.
//
// Installed apps declare themselves with the `buildsuite_apps` hook (e.g. BuildSuite Field, /field,
// from BuildSuite Pro); the boot sends the ones this person may open (buildsuite_core.sdk.apps).
// `title` is a product name and is not translated. Each app is a separate page, so `route` is a
// full-page address, not a route in this SPA.

/** The apps to offer in the switcher: [{ name, title, description, route, icon }]. */
export function buildsuiteApps() {
	const apps = typeof window !== "undefined" ? window.buildsuite_apps : null;
	return Array.isArray(apps) ? apps.filter((a) => a && a.name && a.route) : [];
}

// The other apps on the BuildSuite platform, listed in the app switcher at the top of the
// sidebar (prototype src/data/apps.js). An app is a product with its own page; a module is a
// workspace inside this one and is not listed here. The current app (BuildSuite, /core) is left
// out: the header above the switcher already names it.
//
// `name` is a product name and is not translated. Each app is a separate page, so `href` is a
// full-page address, not a route in this SPA.
// Visibility: the prototype shows every app to everyone, and /field opens for anyone who may open
// /core (www/field.py uses the same has_app_permission), so no per-persona gate is needed.
import { FIELD_ROUTE } from "@/field/route";

export const BUILDSUITE_APPS = [
	{
		id: "field",
		name: "Field",
		desc: "BuildSuite Field, the on-site app: attendance, progress, material, deliveries, approvals.",
		href: FIELD_ROUTE,
		icon: "hard-hat",
	},
];

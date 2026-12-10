// Registers the Field app's service worker (buildsuite_core/field_app/sw.js, served at
// /field-sw.js). It keeps the app's own files so the installed app opens quickly, and shows an
// offline page with no connection; it never keeps data. Production only: the dev server serves
// the source files, which the worker would only get in the way of.
import { FIELD_ROUTE } from "./route";

function register() {
	navigator.serviceWorker.register("/field-sw.js", { scope: FIELD_ROUTE }).catch((error) => {
		console.warn("[buildsuite field] Service worker not registered", error);
	});
}

export function registerServiceWorker() {
	if (import.meta.env.DEV || !("serviceWorker" in navigator)) return;
	// After the page has loaded, so it does not compete with the first paint. The app mounts after
	// the session check, often once the page has already loaded: then register straight away.
	if (document.readyState === "complete") register();
	else window.addEventListener("load", register, { once: true });
}

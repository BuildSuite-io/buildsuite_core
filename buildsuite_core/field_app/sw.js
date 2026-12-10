/* BuildSuite Field service worker. Served at /field-sw.js by buildsuite_core.field_app, which fills
   in the placeholders below for the current frontend build.

   What it does (and only this):
   - keeps the app's own files (the field page's scripts, styles and icons), so the installed app
     opens quickly and on a weak connection; build files are named by their content, so a kept
     copy never goes stale, and a new build gets a new worker that drops the old copies;
   - when the phone has no connection, opens a short "You're offline" page instead of the
     browser's error.
   It never keeps the page itself (it carries the signed-in user) or any /api answer: everything
   the app shows is read live. */

const VERSION = "__VERSION__";
const SCOPE = "__SCOPE__";
const ASSETS = "__ASSETS__";
// The server writes these two in (JSON); never served as they are here.
// eslint-disable-next-line no-undef
const SHELL = __SHELL__;
// eslint-disable-next-line no-undef
const OFFLINE = __OFFLINE__;
const CACHE = `bs-field-${VERSION}`;

self.addEventListener("install", (event) => {
	event.waitUntil(
		caches
			.open(CACHE)
			// One by one, so one missing file does not stop the worker installing.
			.then((cache) => Promise.all(SHELL.map((url) => cache.add(url).catch(() => null))))
			.then(() => self.skipWaiting())
	);
});

self.addEventListener("activate", (event) => {
	event.waitUntil(
		caches
			.keys()
			.then((keys) =>
				Promise.all(
					keys
						.filter((key) => key.startsWith("bs-field-") && key !== CACHE)
						.map((key) => caches.delete(key))
				)
			)
			.then(() => self.clients.claim())
	);
});

function inScope(pathname) {
	return pathname === SCOPE || pathname.startsWith(`${SCOPE}/`);
}

function escapeHtml(text) {
	return String(text).replace(
		/[&<>"']/g,
		(c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
	);
}

function offlinePage() {
	const html = `<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#16A34A"><title>${escapeHtml(OFFLINE.title)}</title>
<style>
:root{color-scheme:light dark}
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
font-family:Inter,system-ui,sans-serif;background:#f7f8fa;color:#1f2937;padding:24px;box-sizing:border-box}
@media (prefers-color-scheme:dark){body{background:#1c1c1e;color:#e5e7eb}}
main{max-width:340px;text-align:center}
h1{font-size:20px;font-weight:600;margin:0 0 8px}
p{font-size:15px;line-height:1.5;margin:0 0 24px;opacity:.75}
button{font:inherit;font-size:16px;font-weight:500;min-height:48px;padding:0 24px;border:0;
border-radius:12px;background:#16A34A;color:#fff}
</style></head><body><main>
<h1>${escapeHtml(OFFLINE.title)}</h1><p>${escapeHtml(OFFLINE.body)}</p>
<button type="button" onclick="location.reload()">${escapeHtml(OFFLINE.retry)}</button>
</main></body></html>`;
	return new Response(html, { headers: { "Content-Type": "text/html; charset=utf-8" } });
}

self.addEventListener("fetch", (event) => {
	const { request } = event;
	if (request.method !== "GET") return;
	const url = new URL(request.url);
	if (url.origin !== self.location.origin) return;

	// The app's build files: the kept copy, else the network (and keep it for next time).
	if (url.pathname.startsWith(ASSETS) || SHELL.includes(url.pathname)) {
		event.respondWith(
			caches.open(CACHE).then((cache) =>
				cache.match(request).then(
					(hit) =>
						hit ||
						fetch(request).then((response) => {
							if (response.ok) cache.put(request, response.clone());
							return response;
						})
				)
			)
		);
		return;
	}

	// The app's pages: always live; with no connection, the offline page.
	if (request.mode === "navigate" && inScope(url.pathname)) {
		event.respondWith(fetch(request).catch(() => offlinePage()));
	}
	// Everything else (/api, files) goes to the network untouched.
});

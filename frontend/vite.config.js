import { readFileSync } from "node:fs";
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import path from "path";
import frappeui from "frappe-ui/vite";

// Resolve the local Frappe backend for the dev-server proxy — from VITE_FRAPPE_HOST
// or the bench's site config — so no host/port is hardcoded in the repo. The proxy
// is dev-only; production assets are served by Frappe at the same origin.
function frappeBackend() {
	if (process.env.VITE_FRAPPE_HOST) return process.env.VITE_FRAPPE_HOST;
	try {
		const cfg = JSON.parse(
			readFileSync(path.resolve(__dirname, "../../../sites/common_site_config.json"), "utf8")
		);
		if (cfg.webserver_port) return `http://localhost:${cfg.webserver_port}`;
	} catch {
		/* not inside a bench (e.g. a CI asset build) — fall back to the Frappe default port */
	}
	return "http://localhost:8000";
}

// BuildSuite Field (/field) is the build's second page (field.html). On the dev server, /field and
// every path under it get that page, as Frappe serves www/field.html in production.
function fieldDevPage() {
	return {
		name: "buildsuite-field-dev-page",
		configureServer(server) {
			server.middlewares.use((req, _res, next) => {
				if (/^\/field(\/[^.]*)?(\?.*)?$/.test(req.url || "")) req.url = "/field.html";
				next();
			});
		},
	};
}

export default defineConfig(({ command }) => ({
	base: command === "build" ? "/assets/buildsuite_core/frontend/" : "/",
	// __FRAPPE_DEV_HOST__ — the dev-only Frappe backend URL (from the bench config),
	// used by getFrappeHost() for cross-origin login/logout/desk redirects in dev.
	// Empty in production builds, so no host is baked into the shipped bundle.
	define: {
		__FRAPPE_DEV_HOST__: JSON.stringify(command === "serve" ? frappeBackend() : ""),
	},
	plugins: [
		// lucideIcons resolves ~icons/lucide/* used inside frappe-ui components.
		// frappeProxy / jinjaBootData / buildConfig are disabled — BuildSuite manages them separately.
		...frappeui({
			lucideIcons: true,
			frappeProxy: false,
			jinjaBootData: false,
			buildConfig: false,
		}),
		vue(),
		fieldDevPage(),
	],
	resolve: {
		alias: [
			{ find: "@", replacement: path.resolve(__dirname, "./src") },
			{
				find: "frappe-ui-config",
				replacement: path.resolve(
					__dirname,
					"./node_modules/frappe-ui/src/utils/config.ts"
				),
			},
			// frappe-ui's request, wrapped by src/utils/frappeRequest.js (a stale CSRF token is
			// refreshed and the request retried once); the wrapper imports the original as -base.
			{
				find: "frappe-ui-frappe-request-base",
				replacement: path.resolve(
					__dirname,
					"./node_modules/frappe-ui/src/utils/frappeRequest.js"
				),
			},
			{
				find: "frappe-ui-frappe-request",
				replacement: path.resolve(__dirname, "./src/utils/frappeRequest.js"),
			},
			{
				find: "frappe-ui-list-resource",
				replacement: path.resolve(
					__dirname,
					"./node_modules/frappe-ui/src/resources/listResource.js"
				),
			},
			{
				find: "frappe-ui-document-resource",
				replacement: path.resolve(
					__dirname,
					"./node_modules/frappe-ui/src/resources/documentResource.js"
				),
			},
			{
				find: "frappe-ui-file-upload-handler",
				replacement: path.resolve(
					__dirname,
					"./node_modules/frappe-ui/src/utils/fileUploadHandler.ts"
				),
			},
			// frappe-ui imports feather-icons as a default export, but modern ESM
			// resolution exposes named exports only. Route bare imports through a shim.
			{
				find: /^feather-icons$/,
				replacement: path.resolve(__dirname, "./src/shims/feather-icons-default.js"),
			},
		],
	},
	// frappe-ui uses ~icons/lucide/* virtual modules resolved by a custom Rollup
	// plugin. Exclude it from esbuild pre-bundling so Vite's plugin pipeline
	// (which has the lucideIcons Rollup plugin) handles it in dev mode.
	// debug is a CJS-only package pulled in transitively by frappe-ui's TextEditor
	// (tiptap). Since frappe-ui is excluded, debug never gets pre-bundled — include
	// it explicitly so esbuild converts it to ESM before the browser sees it.
	optimizeDeps: {
		exclude: ["frappe-ui"],
		include: ["debug"],
	},
	build: {
		outDir: path.resolve(__dirname, "../buildsuite_core/public/frontend"),
		emptyOutDir: true,
		manifest: "manifest.json",
		sourcemap: true,
		rollupOptions: {
			// Two pages: the full app (/core) and BuildSuite Field (/field). www/core.py and
			// www/field.py each read their entry from the build manifest.
			input: {
				index: path.resolve(__dirname, "index.html"),
				field: path.resolve(__dirname, "field.html"),
			},
		},
	},
	server: {
		port: 5173,
		open: true,
		proxy: {
			// The SPA's /api calls in dev are proxied to the Frappe backend; login,
			// logout and desk redirects go cross-origin via getFrappeHost() instead.
			"/api": {
				target: frappeBackend(),
				changeOrigin: true,
				secure: false,
			},
			// Uploaded files (company logos, attachments) live on the Frappe site too. Without
			// this the dev server answers /files/... with the SPA's index.html, so every uploaded
			// image shows broken in dev (production serves both from the same origin).
			"/files": { target: frappeBackend(), changeOrigin: true, secure: false },
			"/private/files": { target: frappeBackend(), changeOrigin: true, secure: false },
		},
	},
}));

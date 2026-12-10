// BuildSuite Field: the phone app for the site team, served at /field (www/field.py) as its own
// page of the frontend build, so a phone loads only what the field screens use, not the desktop
// app. It shares the session, permissions, translations and API clients with /core.
import { createApp } from "vue";
import { createPinia } from "pinia";
import { setConfig } from "frappe-ui-config";
import { frappeRequest } from "frappe-ui-frappe-request";
import "../style.css";
import "./field.css";
import FieldApp from "./FieldApp.vue";
import router from "./router";
import { applyBootToWindow, syncSessionFromCookie } from "@/utils/session";
import { __, installGlobalTranslate } from "@/utils/translate";
import { DEV_BOOT_METHOD } from "@/utils/appRoute";
import { useSessionStore } from "@/stores/session";
import { registerServiceWorker } from "./serviceWorker";

const THEME_STORAGE_KEY = "buildsuite:theme"; // the theme the person chose in the full app

async function hydrateDevBoot() {
	if (!import.meta.env.DEV) return;
	try {
		const response = await fetch(`/api/method/${DEV_BOOT_METHOD}`, {
			method: "POST",
			credentials: "include",
			headers: { "Content-Type": "application/json" },
		});
		const payload = await response.json();
		applyBootToWindow(payload?.message || payload);
	} catch (error) {
		console.warn("[buildsuite field] Failed to hydrate dev boot context", error);
	}
}

function applyTheme() {
	let theme = null;
	try {
		theme = localStorage.getItem(THEME_STORAGE_KEY);
	} catch {
		/* storage blocked: light */
	}
	document.documentElement.classList.toggle("dark", theme === "dark");
}

async function mountApp() {
	syncSessionFromCookie();
	await hydrateDevBoot();
	applyTheme();

	const app = createApp(FieldApp);
	const pinia = createPinia();
	installGlobalTranslate();
	app.config.globalProperties.__ = __;
	setConfig("resourceFetcher", frappeRequest);
	app.use(pinia);

	await useSessionStore(pinia).bootstrapSession();

	app.use(router);
	app.mount("#app");
	registerServiceWorker();
}

mountApp();

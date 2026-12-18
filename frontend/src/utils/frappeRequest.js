// The request every SPA call goes through (/core and /field): frappe-ui's frappeRequest, plus a
// recovery from a stale session token. Vite aliases "frappe-ui-frappe-request" to this file, so
// createResource, the list and document resources and every api module use it.
//
// A tab keeps the CSRF token it was served with. When the session changes under it (signed out
// and in again, a persona switch in another tab, an expired session renewed) every write is
// refused with Frappe's CSRFTokenError ("Invalid Request"). Then the current session's token is
// read with a GET (which needs no token) and the request is retried once. When the person signed
// in is no longer the one the page started as, or nobody is signed in, the page reloads so the app
// starts again as the right person.
import { frappeRequest as baseFrappeRequest } from "frappe-ui-frappe-request-base";
import { getFrappeHost } from "./session";

const TOKEN_URL = "/api/method/buildsuite_core.api.session.get_csrf_token";

let refreshing = null;

export function isCsrfError(err) {
	const type = err?.exc_type || "";
	return type === "CSRFTokenError" || type.endsWith(".CSRFTokenError");
}

function restart() {
	window.location.reload();
}

async function readSessionToken() {
	let response;
	try {
		response = await fetch(`${getFrappeHost()}${TOKEN_URL}`, {
			method: "GET",
			credentials: "include",
			headers: { Accept: "application/json" },
		});
	} catch {
		return false; // offline: the original error stands
	}
	if (response.status === 401 || response.status === 403) {
		restart(); // signed out: the page sends the person to the login page
		return false;
	}
	if (!response.ok) return false;
	let session = {};
	try {
		session = (await response.json())?.message || {};
	} catch {
		return false;
	}
	const booted = window.session_user;
	if (
		!session.user ||
		session.user === "Guest" ||
		(booted && booted !== "Guest" && session.user !== booted)
	) {
		restart();
		return false;
	}
	if (!session.csrf_token) return false;
	window.csrf_token = session.csrf_token;
	return true;
}

/** Fetch the current session's token into window.csrf_token. Resolves true when a request may be
 * retried; reloads the page (and resolves false) when the person signed in changed. Concurrent
 * callers share one GET. */
export function refreshCsrfToken() {
	if (!refreshing) {
		refreshing = readSessionToken().finally(() => {
			refreshing = null;
		});
	}
	return refreshing;
}

/** Run a request (a function returning a promise) and, when it is refused for a stale token,
 * refresh the token and run it once more. */
export async function withCsrfRetry(run) {
	try {
		return await run();
	} catch (err) {
		if (isCsrfError(err) && (await refreshCsrfToken())) return run();
		throw err;
	}
}

/** A GET sends its params in the address, and frappe-ui writes every value there as text, so an
 * unset one would reach the server as the word "undefined" or "null" (a filter of "undefined" is
 * refused, a project of "undefined" matches nothing). Unset params are left out instead, so the
 * server sees them as not given. A POST body is JSON, which already drops undefined. */
export function withoutUnsetParams(options) {
	if ((options.method || "").toUpperCase() !== "GET" || !options.params) return options;
	const params = {};
	for (const [key, value] of Object.entries(options.params)) {
		if (value !== undefined && value !== null) params[key] = value;
	}
	return { ...options, params };
}

export function frappeRequest(options = {}) {
	// onError is called once, with the final error, not for a first attempt that is retried.
	const { onError, ...rest } = options;
	const request = withoutUnsetParams(rest);
	return withCsrfRetry(() => baseFrappeRequest(request)).catch((err) => {
		if (onError) onError(err);
		throw err;
	});
}

/** fetch() for a multipart write (an upload) with the current token, retried once on a stale
 * token. Resolves to the Response. */
export async function postWithCsrfRetry(url, body) {
	const send = () =>
		fetch(url, {
			method: "POST",
			credentials: "include",
			headers: { "X-Frappe-CSRF-Token": window.csrf_token || "" },
			body,
		});
	const response = await send();
	if (response.status !== 400) return response;
	let payload = null;
	try {
		payload = await response.clone().json();
	} catch {
		return response;
	}
	if (isCsrfError(payload) && (await refreshCsrfToken())) return send();
	return response;
}

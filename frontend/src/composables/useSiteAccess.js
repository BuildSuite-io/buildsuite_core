// The trial state for the shell (tag and banner). Asks BuildSuite Pro's site-access endpoint once.
// Pro is optional: on a site without it the call fails and nothing is drawn. Core does not depend on
// Pro, so a failure here must never break the app.
import { ref } from "vue";
import { frappeRequest } from "frappe-ui-frappe-request";

const access = ref(null);
let started = false;

export function useSiteAccess() {
	async function load() {
		if (started) return;
		started = true;
		try {
			access.value = await frappeRequest({
				url: "buildsuite_pro.site_access.api.get_my_access",
				method: "GET",
			});
		} catch {
			access.value = null;
		}
	}
	return { access, load };
}

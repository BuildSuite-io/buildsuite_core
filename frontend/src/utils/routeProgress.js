import { ref } from "vue";

// Whether a page change is under way: set when a navigation starts and cleared when it ends,
// fails or is cancelled. A page's code is fetched on first visit (lazy routes), and the
// access guards may call the server, so the old page can stay on screen for a moment; the
// shell shows a progress bar meanwhile (RouteProgressBar.vue) so a click never looks ignored.
export const navigating = ref(false);

export function installRouteProgress(router) {
	router.beforeEach(() => {
		navigating.value = true;
	});
	router.afterEach(() => {
		navigating.value = false;
	});
	router.onError(() => {
		navigating.value = false;
	});
}

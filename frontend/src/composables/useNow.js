// The clock a page reads when what it shows depends on the time of day (prototype S451).
//
// One shared ref, ticking each minute while any component uses it. A computed that calls
// `new Date()` itself has nothing reactive to watch, so it is worked out once: a home page opened
// in the morning kept saying "Good morning" all night.
import { ref, onScopeDispose } from "vue";

const now = ref(new Date());
let users = 0;
let timer = null;

export function useNow() {
	if (users++ === 0) {
		now.value = new Date();
		timer = setInterval(() => {
			now.value = new Date();
		}, 60000);
	}
	onScopeDispose(() => {
		if (--users === 0) {
			clearInterval(timer);
			timer = null;
		}
	});
	return now;
}

// Morning from 05:00, afternoon from 12:00, evening from 17:00 until morning. Past midnight is
// still evening: nobody says "Good morning" at 1 AM. Untranslated: pass it through __().
export function greetingFor(date) {
	const h = date.getHours();
	if (h >= 5 && h < 12) return "Good morning";
	if (h >= 12 && h < 17) return "Good afternoon";
	return "Good evening";
}

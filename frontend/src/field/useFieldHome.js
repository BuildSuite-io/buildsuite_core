// The Field home's data, shared by the shell (who is signed in, for the avatar) and the home
// screen. One call (api.field.get_home); loaded again each time the home is opened.
import { ref } from "vue";
import { getFieldHome } from "@/data/fieldApi";

const home = ref(null);
const loading = ref(false);
const error = ref("");
let seq = 0;

export function useFieldHome() {
	async function load() {
		const mine = ++seq;
		loading.value = true;
		error.value = "";
		try {
			const data = await getFieldHome();
			if (mine === seq) home.value = data;
		} catch (err) {
			if (mine === seq) error.value = err.message;
		} finally {
			if (mine === seq) loading.value = false;
		}
	}
	return { home, loading, error, load };
}

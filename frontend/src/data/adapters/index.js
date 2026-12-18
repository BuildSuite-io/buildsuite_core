import { createRemoteDataAdapter } from "./remoteDataAdapter";

// The data adapter views read and write Frappe records through (frappe-ui resources).
export function createDataAdapter() {
	return createRemoteDataAdapter();
}

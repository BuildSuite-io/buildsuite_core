// The props every workspace Extension SDK slot passes to its components: cheap, read from the
// workspace list the app loaded on boot (store.workspaces).
//   { workspace: slug, label, access: the user's access hint (full, read, approve, ...), route }
export function workspaceSlotContext(store, slug) {
	const info = store.workspaceInfo(slug);
	return {
		workspace: slug,
		label: info?.name || "",
		access: info?.access || null,
		route: info?.to || "",
	};
}

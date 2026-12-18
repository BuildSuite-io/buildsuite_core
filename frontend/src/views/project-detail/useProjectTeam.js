// The project page's team: the members read from the project's custom_team_members child table
// (mapped in the page's read transform), each member's persona (the Role column) read from their
// User record, and the add / remove calls (persisted via the backend API). Called by the page at
// the point its team block stood, so the persona fetch keeps its place in the page's load order.
import { ref, computed, watch } from "vue";
import { __ } from "@/utils/translate";
import { showToast } from "@/utils/appToast";
import { addProjectTeamMember, removeProjectTeamMember } from "@/data/projectTeamApi";

export function useProjectTeam({
	project,
	resolvedProjectId,
	projectResource,
	adapter,
	confirmDialog,
}) {
	const TEAM_COLORS = [
		"bg-brand-600",
		"bg-info-600",
		"bg-violet-600",
		"bg-amber-600",
		"bg-rose-600",
		"bg-emerald-600",
	];
	function initialsOf(name) {
		return (
			String(name || "?")
				.trim()
				.split(/\s+/)
				.map((w) => w[0])
				.slice(0, 2)
				.join("")
				.toUpperCase() || "?"
		);
	}
	function colorOf(id) {
		let h = 0;
		for (const ch of String(id)) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
		return TEAM_COLORS[h % TEAM_COLORS.length];
	}
	// Resolve each team member's persona (the "Role" column) from their User record.
	// The Project Team child row only carries user + full_name, so the human-readable
	// role lives on the User's `persona` custom field — same as the prototype shows.
	const teamUserIds = computed(() =>
		(project.value?.teamMembers || []).map((m) => m.user).filter(Boolean)
	);
	const teamUsersResource = ref(null);
	watch(
		teamUserIds,
		(ids) => {
			if (!ids.length) {
				teamUsersResource.value = null;
				return;
			}
			teamUsersResource.value = adapter.list("User", {
				fields: ["name", "persona"],
				filters: [["name", "in", ids]],
				pageLength: ids.length,
				cache: `buildsuite-team-personas:${ids.slice().sort().join(",")}`,
				transform: (rows) =>
					rows.map((r) => ({ name: r?.name, persona: r?.persona || "" })),
			});
		},
		{ immediate: true }
	);
	const teamPersonaMap = computed(() => {
		const raw = teamUsersResource.value?.data;
		const rows = Array.isArray(raw) ? raw : Array.isArray(raw?.value) ? raw.value : [];
		const map = {};
		for (const r of rows) map[r.name] = r.persona;
		return map;
	});
	const projectTeam = computed(() =>
		(project.value?.teamMembers || []).map((m) => ({
			id: m.user,
			name: m.fullName || m.user,
			role: teamPersonaMap.value[m.user] || "", // the user's persona, e.g. "Project Manager"
			initials: initialsOf(m.fullName || m.user),
			color: colorOf(m.user),
		}))
	);

	// Users already on the team (+ the PM) — excluded from the add picker.
	const excludeTeamUsers = computed(() => {
		const ids = projectTeam.value.map((m) => m.id);
		if (project.value?.pm) ids.push(project.value.pm);
		return Array.from(new Set(ids));
	});

	// Add-team-member modal state.
	const teamModalOpen = ref(false);
	const teamPickUserId = ref("");
	const teamSaving = ref(false);
	const teamError = ref("");
	function openTeamModal() {
		teamPickUserId.value = "";
		teamError.value = "";
		teamModalOpen.value = true;
	}
	function closeTeamModal() {
		teamModalOpen.value = false;
	}
	async function confirmAddMember() {
		if (!teamPickUserId.value) return;
		teamSaving.value = true;
		teamError.value = "";
		try {
			await addProjectTeamMember(resolvedProjectId.value, teamPickUserId.value);
			teamModalOpen.value = false;
			projectResource.value?.reload?.();
			showToast(__("Team member added"));
		} catch (err) {
			teamError.value = err?.message || __("Failed to add team member");
		} finally {
			teamSaving.value = false;
		}
	}
	async function removeTeamMember(userId) {
		if (!userId) return;
		const m = projectTeam.value.find((x) => x.id === userId);
		const ok = await confirmDialog({
			title: __("Remove team member"),
			message: __("Remove {0} from this project's team?", [m?.name || userId]),
			confirmLabel: __("Remove"),
			destructive: true,
		});
		if (!ok) return;
		try {
			await removeProjectTeamMember(resolvedProjectId.value, userId);
			projectResource.value?.reload?.();
			showToast(__("Team member removed"));
		} catch (err) {
			showToast(err?.message || __("Failed to remove team member"), "error");
		}
	}

	return {
		projectTeam,
		excludeTeamUsers,
		teamModalOpen,
		teamPickUserId,
		teamSaving,
		teamError,
		openTeamModal,
		closeTeamModal,
		confirmAddMember,
		removeTeamMember,
	};
}

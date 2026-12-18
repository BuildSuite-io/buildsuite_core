// The project page's schedule figures, all derived from the project (no fetches): the elapsed /
// total / remaining days for the Overview hero, the days running behind, and the progress-bar
// colour (schedule variance) used by the Overview and the Subprojects tab.
import { computed } from "vue";

export function useProjectScheduleHealth(project) {
	// Schedule helpers — elapsed / total / remaining days, plus a planned-progress
	// % that we render alongside actual progress in the Overview hero so the user
	// sees expected-vs-actual at a glance.
	const scheduleSummary = computed(() => {
		const p = project.value;
		if (!p || !p.startDate || !p.endDate) return null;
		const start = new Date(p.startDate).getTime();
		const end = new Date(p.endDate).getTime();
		const today = new Date().getTime();
		const total = end - start;
		if (total <= 0) return null;
		const totalDays = Math.ceil(total / 86400000);
		const elapsedRaw = today - start;
		const elapsedDays = Math.max(0, Math.min(totalDays, Math.ceil(elapsedRaw / 86400000)));
		const remainingDays = Math.max(0, Math.ceil((end - today) / 86400000));
		const elapsedPct = Math.max(0, Math.min(100, (elapsedRaw / total) * 100));
		return { totalDays, elapsedDays, remainingDays, elapsedPct };
	});

	// Days the project is running behind expected schedule. Same logic as the
	// Project Dashboard helper — larger of progress-slip and calendar overrun.
	const delayedDays = computed(() => {
		const p = project.value;
		if (!p || !p.endDate) return 0;
		const today = new Date();
		const end = new Date(p.endDate).getTime();
		const overdueDays =
			today.getTime() > end && p.progress < 100
				? Math.ceil((today.getTime() - end) / 86400000)
				: 0;
		// Progress slip needs a planned span; a project with only an end date can still be overdue.
		if (!p.startDate) return overdueDays;
		const start = new Date(p.startDate).getTime();
		const total = end - start;
		if (total <= 0) return overdueDays;
		const totalDays = total / 86400000;
		const elapsed = Math.max(0, today.getTime() - start);
		const expectedPct = Math.min(100, (elapsed / total) * 100);
		const progressSlip =
			expectedPct > p.progress
				? Math.ceil(((expectedPct - p.progress) / 100) * totalDays)
				: 0;
		return Math.max(progressSlip, overdueDays);
	});

	// Schedule-based variance + progress-bar color, same as the list view.
	const today = new Date();
	function scheduleVariance(p) {
		const start = new Date(p.startDate).getTime();
		const end = new Date(p.endDate).getTime();
		const total = end - start;
		if (total <= 0) return 0;
		const elapsed = Math.max(0, Math.min(total, today.getTime() - start));
		const expected = (elapsed / total) * 100;
		if (expected <= 0) return 0;
		return ((expected - p.progress) / expected) * 100;
	}
	function progressBarColor(p) {
		if (!p) return "bg-ink-300";
		const v = scheduleVariance(p);
		if (v > 15) return "bg-danger-500";
		if (v > 5) return "bg-warning-500";
		return "bg-success-500";
	}

	return { scheduleSummary, delayedDays, progressBarColor };
}

// The one schedule signal a project shows. A project that is past its end date or behind plan reads
// "Delayed" instead of its stored status, so "New" never sits next to "Delayed by 12d". A finished
// or stopped project keeps its own status. Display only: the stored project_status is not changed.
const RUNNING_STATUSES = ["New", "Open", "Ongoing"];

export function shownProjectStatus(status, isLate) {
	return isLate && RUNNING_STATUSES.includes(status) ? "Delayed" : status;
}

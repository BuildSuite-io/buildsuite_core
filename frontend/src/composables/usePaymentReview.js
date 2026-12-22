// Submit / Reject / Withdraw for payments in review (finance_payment.review_payments,
// withdraw_payment), used by the In review tab of Project Finance › Payments and its preview popup,
// so both behave the same. `onDone` reloads the lists after a step.
import { ref } from "vue";
import { useConfirm } from "@/composables/useConfirm";
import { reviewPayments, withdrawPayment } from "@/data/financePaymentApi";
import { fmtINR, fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

// The admin roles, which may always take a workflow step: named as "an admin", not one by one.
const ADMIN_ROLES = new Set(["BuildSuite Administrator", "System Manager", "Administrator"]);

/** Who submits a payment in review, from the workflow's roles, in plain words: "Director or an
 * admin" rather than "BuildSuite Director, BuildSuite Administrator, System Manager". */
export function approverLabel(roles = []) {
	const named = roles
		.filter((r) => !ADMIN_ROLES.has(r))
		.map((r) => __(r.replace(/^BuildSuite /, "")));
	const admin = roles.some((r) => ADMIN_ROLES.has(r));
	if (!named.length) return admin ? __("an admin") : "";
	const list = named.join(", ");
	return admin ? __("{0} or an admin", [list]) : list;
}

/** What to tell the person after recording a payment: posted, or waiting in review. */
export function paymentNotice(res, posted) {
	if (!res?.in_review) return posted;
	const who = approverLabel(res.approvers || []);
	return __("{0} is in review. It is posted when {1} submits it (Payments › In review).", [
		res.payment_entry,
		who || __("the approver"),
	]);
}

export function usePaymentReview(onDone) {
	const confirmDialog = useConfirm();
	const notice = ref("");
	const rejecting = ref(null);
	const rejectReason = ref("");
	const busy = ref(false);

	async function run(names, action, reason) {
		busy.value = true;
		try {
			const res = await reviewPayments(names, action, reason);
			await onDone?.();
			return res;
		} catch (err) {
			return { done: [], failed: [{ name: "", reason: err.message }] };
		} finally {
			busy.value = false;
		}
	}

	async function submit(r) {
		const ok = await confirmDialog({
			title: __("Submit {0}?", [r.name]),
			message: `${__("{0} of {1} — {2}, {3}.", [
				__(r.type),
				fmtINR(r.amount),
				r.ref ? `${r.party} (${r.ref})` : r.party,
				fmtDate(r.date),
			])}\n\n${__("Submitting posts it: balances and outstandings move.")}`,
			confirmLabel: __("Submit"),
		});
		if (!ok) return false;
		const res = await run([r.name], "submit");
		notice.value = res.failed.length ? `${r.name}: ${res.failed[0].reason}` : "";
		return !res.failed.length;
	}
	function startReject(r) {
		rejecting.value = r;
		rejectReason.value = "";
		notice.value = "";
	}
	async function confirmReject() {
		if (!rejectReason.value.trim()) {
			notice.value = __("Give a reason for rejecting the payment.");
			return;
		}
		const res = await run([rejecting.value.name], "reject", rejectReason.value.trim());
		if (res.failed.length) {
			notice.value = res.failed[0].reason;
			return;
		}
		rejecting.value = null;
		rejectReason.value = "";
		notice.value = "";
	}
	async function withdraw(r) {
		const ok = await confirmDialog({
			title: __("Withdraw {0}?", [r.name]),
			message: __("It is taken out of review and deleted. Nothing was posted."),
			confirmLabel: __("Withdraw"),
			destructive: true,
		});
		if (!ok) return false;
		try {
			await withdrawPayment(r.name);
			notice.value = "";
			await onDone?.();
			return true;
		} catch (err) {
			notice.value = err.message;
			return false;
		}
	}
	/** Days a payment has waited in review. */
	function ageDays(r) {
		if (!r?.raised_at) return 0;
		const raised = new Date(r.raised_at.replace(" ", "T")).getTime();
		return Math.max(0, Math.floor((Date.now() - raised) / 86400000));
	}
	return {
		notice,
		rejecting,
		rejectReason,
		busy,
		run,
		submit,
		startReject,
		confirmReject,
		withdraw,
		ageDays,
	};
}

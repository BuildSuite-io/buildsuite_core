// How a project's client is billed (server rules: utils/project_billing.py).
import { __ } from "@/utils/translate";

export const STAGES = "Payment Stages";
export const CLAIMS = "Progress Claims";
export const BOTH = "Stages and Claims";
export const RUNNING = "Running bills";

/** The choices, as ChoiceCards options. */
export const billingMethods = () => [
	{
		key: STAGES,
		label: __("Payment stages"),
		sub: __("A fixed price, paid in agreed parts as stages finish or on dates."),
	},
	{
		key: CLAIMS,
		label: __("Progress claims"),
		sub: __("The client pays for the work done so far, claim by claim."),
	},
	{
		key: BOTH,
		label: __("Stages and claims"),
		sub: __("Part in stages, such as an advance, and the rest by claims."),
	},
];
export const billingMethod = (key) => billingMethods().find((m) => m.key === key);

/** What payment terms say: running bills among them mean claims as well as stages. */
export const methodForTerms = (milestones) =>
	!milestones?.length ? CLAIMS : milestones.some((m) => m.payable === RUNNING) ? BOTH : STAGES;

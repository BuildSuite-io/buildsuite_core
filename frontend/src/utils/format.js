// Formatting helpers used across views.
import { ref } from "vue";
import { currentLang } from "./translate";

// Site currency + decimals from the boot payload (set in www/core.py) — the pre-boot fallback.
function defs() {
	return (typeof window !== "undefined" && window.sysdefaults) || {};
}

// The currency the SPA renders amounts in: the active (or default) company's default_currency. The
// store sets it (setDisplayCurrency) once companies load and again whenever the company switches.
// It's a ref so every fmtCurrency()/currencySymbol() call made during a component's render re-runs
// when it changes — switching company reformats every amount on screen without touching a single
// call site. Starts from the boot default so the first paint isn't wrong before the store narrows it.
const displayCurrency = ref(defs().currency || "INR");

export function setDisplayCurrency(code) {
	if (code) displayCurrency.value = code;
}
export function getDisplayCurrency() {
	return displayCurrency.value;
}

// Arabic UI: Arabic words (month names, "million", currency symbols) but ALWAYS Latin digits 0-9.
// The `-u-nu-latn` extension pins the numbering system (some engines/regions default `ar` to
// Arabic-Indic digits); every formatter below also passes `numberingSystem: 'latn'` for safety.
const ARABIC_LOCALE = "ar-u-nu-latn";

export function isArabicUi() {
	return (
		String(currentLang() || "")
			.toLowerCase()
			.split("-")[0] === "ar"
	);
}

// INR groups in lakh/crore (en-IN); everything else uses en-US grouping. `narrowSymbol` forces the
// symbol (₹, ₦, $, €) over the ISO code some locale/currency pairs would otherwise render.
// Arabic users get the Arabic locale with Latin digits (standard 3-digit grouping).
function localeFor(currency) {
	if (isArabicUi()) return ARABIC_LOCALE;
	return currency === "INR" ? "en-IN" : "en-US";
}

// Locale for numbers in the user's language: use with `Intl.NumberFormat` / `toLocaleString` and
// spread `LATN` into the options, e.g. `n.toLocaleString(numberLocale(), { ...LATN })`.
export function numberLocale(currency = displayCurrency.value) {
	return localeFor(currency);
}

// Locale for dates: Arabic month names (Gregorian, Latin digits) for Arabic users, else en-IN
// ("05 Mar 2026"), the app's date style. Spread `LATN` into the options as well.
export function dateLocale() {
	return isArabicUi() ? ARABIC_LOCALE : "en-IN";
}

// Options to spread into any Intl/toLocale* call so digits stay Latin (and the calendar Gregorian).
export const LATN = Object.freeze({ numberingSystem: "latn" });
export const LATN_DATE = Object.freeze({ numberingSystem: "latn", calendar: "gregory" });

// A plain number in the user's language, Latin digits: fmtNumber(1234.5, 2) -> 1,234.50
export function fmtNumber(value, precision) {
	const n = Number(value) || 0;
	const opts = { ...LATN };
	if (precision != null && precision !== "") {
		opts.minimumFractionDigits = precision;
		opts.maximumFractionDigits = precision;
	}
	return new Intl.NumberFormat(numberLocale(), opts).format(n);
}

// fmtCurrency(150000) -> the active company's currency, e.g. ₦150,000.00 ; fmtCurrency(150000, 'USD') -> $150,000.00
export function fmtCurrency(value, currency = displayCurrency.value, precision) {
	if (value == null || value === "") value = 0;
	if (precision == null || precision === "") {
		const p = Number(defs().currency_precision);
		precision = p > 0 ? p : 2;
	}
	return new Intl.NumberFormat(localeFor(currency), {
		style: "currency",
		currency,
		currencyDisplay: "narrowSymbol",
		...LATN,
		minimumFractionDigits: precision,
		maximumFractionDigits: precision,
	}).format(Number(value) || 0);
}

// Compact: ₹1.5Cr / $1.5M etc.
export function fmtCompactCurrency(value, currency = displayCurrency.value) {
	if (value == null || value === "") value = 0;
	return new Intl.NumberFormat(localeFor(currency), {
		style: "currency",
		currency,
		currencyDisplay: "narrowSymbol",
		notation: "compact",
		...LATN,
		maximumFractionDigits: 1,
	}).format(Number(value) || 0);
}

// Just the currency symbol (₹, ₦, $, €…) for the active company — for field labels and input
// adornments that can't route a number through fmtCurrency. Reactive via the same ref, so a label
// using it re-renders when the company switches.
export function currencySymbol(currency = displayCurrency.value) {
	try {
		const parts = new Intl.NumberFormat(localeFor(currency), {
			style: "currency",
			currency,
			currencyDisplay: "narrowSymbol",
			...LATN,
			maximumFractionDigits: 0,
		}).formatToParts(0);
		const sym = parts.find((p) => p.type === "currency");
		return sym ? sym.value : currency;
	} catch {
		return currency;
	}
}

// Legacy aliases — now follow the active company currency, not hardcoded ₹.
export const fmtINR = fmtCurrency;
export const fmtCompactINR = fmtCompactCurrency;

export function fmtDate(d) {
	if (!d) return "—";
	try {
		return new Date(d).toLocaleDateString(dateLocale(), {
			...LATN_DATE,
			day: "2-digit",
			month: "short",
			year: "numeric",
		});
	} catch (e) {
		return d;
	}
}

export function daysBetween(a, b) {
	if (!a || !b) return 0;
	const d1 = new Date(a);
	const d2 = new Date(b);
	return Math.round((d2 - d1) / 86400000);
}

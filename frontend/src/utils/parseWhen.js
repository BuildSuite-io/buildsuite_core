// A date from the words of a to-do, the way people type it: "call the supplier Friday",
// "chase the bill tomorrow", "site visit next week", "renew the insurance in 10 days".
// Returns { date: "YYYY-MM-DD" | null, rest } where rest is the text without the date words.
// English words only; anything else is kept as text and the to-do simply has no date.

const SHORT = { sun: 0, mon: 1, tue: 2, wed: 3, thu: 4, fri: 5, sat: 6 };

export function isoDate(d) {
	const y = d.getFullYear();
	const m = String(d.getMonth() + 1).padStart(2, "0");
	const day = String(d.getDate()).padStart(2, "0");
	return `${y}-${m}-${day}`;
}

function addDays(d, n) {
	const out = new Date(d.getFullYear(), d.getMonth(), d.getDate());
	out.setDate(out.getDate() + n);
	return out;
}

const RULES = [
	{ re: /\b(?:by |on |due )?today\b/i, at: () => 0 },
	{ re: /\b(?:by |on |due )?tomorrow\b/i, at: () => 1 },
	{ re: /\b(?:by |due )?next week\b/i, at: (now) => (8 - now.getDay()) % 7 || 7 }, // next Monday
	{ re: /\bin (\d{1,3}) days?\b/i, at: (_now, m) => Number(m[1]) },
	{
		re: /\b(?:by |on |due |this |next )?(sun(?:day)?|mon(?:day)?|tue(?:s|sday)?|wed(?:nesday)?|thu(?:r|rs|rsday)?|fri(?:day)?|sat(?:urday)?)\b/i,
		at: (now, m) => {
			const target = SHORT[m[1].slice(0, 3).toLowerCase()];
			if (target === undefined) return null;
			let diff = (target - now.getDay() + 7) % 7;
			if (diff === 0) diff = 7; // "Friday" said on a Friday means next Friday
			if (/^next /i.test(m[0])) diff += diff < 7 ? 7 : 0;
			return diff;
		},
	},
];

export function parseWhen(text, now = new Date()) {
	const raw = String(text || "").trim();
	for (const rule of RULES) {
		const m = raw.match(rule.re);
		if (!m) continue;
		const days = rule.at(now, m);
		if (days == null) continue;
		const rest = (raw.slice(0, m.index) + raw.slice(m.index + m[0].length))
			.replace(/\s{2,}/g, " ")
			.replace(/\s+([,.;:])/g, "$1")
			.trim();
		return { date: isoDate(addDays(now, days)), rest: rest || raw };
	}
	return { date: null, rest: raw };
}

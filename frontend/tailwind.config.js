/** @type {import('tailwindcss').Config} */
export default {
	content: [
		"./index.html",
		"./field.html",
		"./src/**/*.{vue,js,ts,jsx,tsx}",
		// frappe-ui's TextEditor (RichTextEditor.vue) is imported from source, so Tailwind must scan
		// it too — otherwise its utility classes (e.g. the colour-picker's grid-cols-6 + text-red-600
		// swatches) are never generated and the menu renders unstyled (bare "A"s, no grid).
		"./node_modules/frappe-ui/src/**/*.{vue,js,ts}",
	],
	darkMode: "class",
	theme: {
		extend: {
			fontFamily: {
				// Inter covers Latin; the browser falls back per glyph to IBM Plex Sans Arabic for Arabic.
				sans: [
					"Inter",
					"IBM Plex Sans Arabic",
					"ui-sans-serif",
					"system-ui",
					"sans-serif",
				],
				mono: ["JetBrains Mono", "ui-monospace", "monospace"],
			},
			colors: {
				// BuildSuite brand — derived from the green B hexagon logo
				brand: {
					50: "#F0FDF4",
					100: "#DCFCE7",
					200: "#BBF7D0",
					300: "#86EFAC",
					400: "#4ADE80",
					500: "#22C55E",
					600: "#16A34A",
					700: "#15803D",
					800: "#166534",
					900: "#14532D",
					950: "#052E16",
				},
				ink: {
					50: "#F8FAFC",
					100: "#F1F5F9",
					200: "#E2E8F0",
					300: "#CBD5E1",
					400: "#94A3B8",
					500: "#64748B",
					600: "#475569",
					700: "#334155",
					800: "#1E293B",
					900: "#0F172A",
				},
				success: {
					50: "#ECFDF5",
					100: "#D1FAE5",
					200: "#A7F3D0",
					300: "#6EE7B7",
					400: "#34D399",
					500: "#10B981",
					600: "#059669",
					700: "#047857",
					800: "#065F46",
					950: "#022C22",
				},
				warning: {
					50: "#FFFBEB",
					100: "#FEF3C7",
					200: "#FDE68A",
					300: "#FCD34D",
					400: "#FBBF24",
					500: "#F59E0B",
					600: "#D97706",
					700: "#B45309",
					800: "#92400E",
					950: "#451A03",
				},
				danger: {
					50: "#FEF2F2",
					100: "#FEE2E2",
					200: "#FECACA",
					300: "#FCA5A5",
					400: "#F87171",
					500: "#EF4444",
					600: "#DC2626",
					700: "#B91C1C",
					800: "#991B1B",
					950: "#450A0A",
				},
				info: {
					50: "#EFF6FF",
					100: "#DBEAFE",
					200: "#BFDBFE",
					300: "#93C5FD",
					400: "#60A5FA",
					500: "#3B82F6",
					600: "#2563EB",
					700: "#1D4ED8",
					800: "#1E40AF",
					950: "#172554",
				},
			},
			boxShadow: {
				"fp-sm": "0 1px 2px rgba(15, 23, 42, 0.04)",
				fp: "0 1px 3px rgba(15, 23, 42, 0.06), 0 1px 2px rgba(15, 23, 42, 0.04)",
				"fp-md":
					"0 4px 6px -1px rgba(15, 23, 42, 0.07), 0 2px 4px -2px rgba(15, 23, 42, 0.05)",
				"fp-lg": "0 10px 15px -3px rgba(15, 23, 42, 0.08)",
			},
		},
	},
	plugins: [],
};

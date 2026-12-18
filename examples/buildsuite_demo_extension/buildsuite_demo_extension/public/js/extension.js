// The demo extension: a plain ES module, no build step. It receives Core's SDK (Vue, the controls,
// the registries) and adds a page, a slot component and a workspace tile.

export default function register(sdk) {
	const { h } = sdk.vue;
	const { DeskPage, DeskSection } = sdk.controls;
	const { __ } = sdk.utils;

	// 1. A page inside the app shell.
	const DemoPage = {
		name: "DemoExtensionPage",
		setup() {
			return () =>
				h(
					DeskPage,
					{
						title: __("Demo extension"),
						subtitle: __("This page comes from the buildsuite_demo_extension app."),
						breadcrumbs: [
							{ label: __("Home"), to: "/home" },
							{ label: __("Demo extension") },
						],
					},
					{
						default: () =>
							h(DeskSection, { title: __("What this proves"), cols: 1 }, () =>
								h(
									"ul",
									{ class: "text-sm text-ink-700 list-disc pl-5 space-y-1" },
									[
										h(
											"li",
											__("A separate Frappe app added this page at runtime.")
										),
										h(
											"li",
											__(
												"The page is built from Core's own controls (DeskPage, DeskSection)."
											)
										),
										h(
											"li",
											__(
												"Core was not rebuilt and knows nothing about this app."
											)
										),
									]
								)
							),
					}
				);
		},
	};
	sdk.routes.add({ path: "demo-extension", name: "demo-extension", component: DemoPage });

	// 2. A component in a slot every page has (here: the top of the Settings page).
	const Banner = {
		name: "DemoExtensionBanner",
		setup() {
			return () =>
				h(
					"div",
					{
						class: "mb-3 px-3 py-2 text-xs border border-ink-200 bg-ink-50 text-ink-700",
						style: "border-radius: 6px",
						"data-test": "demo-extension-banner",
					},
					__("Added by the demo extension through the slot page.settings.top.")
				);
		},
	};
	sdk.slots.add("page.settings.top", Banner);

	// 3. A workspace tile.
	sdk.workspaces.addTile("sales", {
		label: __("Demo extension"),
		description: __("A page added by an installed app"),
		to: "/demo-extension",
		icon: "🧩",
	});

	// 4. Wrap a Core page: Core Settings gets a notice above it, the Core view renders unchanged below.
	const CoreSettingsFrame = {
		name: "DemoCoreSettingsFrame",
		inheritAttrs: false,
		props: { original: { type: Object, required: true } },
		setup(props, { attrs }) {
			return () => [
				h(
					"div",
					{
						class: "mb-3 px-3 py-2 text-xs border border-ink-200 bg-ink-50 text-ink-700",
						style: "border-radius: 6px",
						"data-test": "demo-wrapped-notice",
					},
					__(
						"This page is wrapped by the demo extension; the Core view is unchanged below."
					)
				),
				h(props.original, attrs),
			];
		},
	};
	sdk.views.wrap("settings-core", CoreSettingsFrame);

	// 5. Replace a Core page: the app-icon diagnostics page becomes a page from this app.
	sdk.views.override("settings-app-icon-diagnostics", {
		name: "DemoDiagnosticsOverride",
		setup() {
			return () =>
				h(DeskPage, { title: __("Diagnostics (overridden)") }, () =>
					h(
						"p",
						{ class: "text-sm text-ink-700", "data-test": "demo-overridden" },
						__("This page replaces the Core view and comes from the demo extension.")
					)
				);
		},
	});

	// 6. Hooks on the generic DocType form ("*" = every doctype) and a slot on one doctype's form.
	sdk.doctype("*").on({
		onLoad() {
			window.__demoDocHooks = (window.__demoDocHooks || 0) + 1; // lets the test see it ran
		},
		beforeSave(payload) {
			const bad = Object.values(payload).some(
				(v) => typeof v === "string" && v.includes("FORBIDDEN-DEMO")
			);
			if (bad) throw new Error(__("The demo extension refuses this value."));
		},
	});
	sdk.slots.add("form.Account Category.top", {
		name: "DemoFormNotice",
		setup() {
			return () =>
				h(
					"div",
					{
						class: "mb-3 px-3 py-2 text-xs border border-ink-200 bg-ink-50 text-ink-700",
						style: "border-radius: 6px",
						"data-test": "demo-form-notice",
					},
					__(
						"Added to this form by the demo extension (slot form.Account Category.top)."
					)
				);
		},
	});

	// 8. A Custom Field on a bespoke form: the field ships as a fixture; here is its control.
	//    The slot's component receives `custom` (read and write) and the whole `form`.
	const RegionControl = {
		name: "DemoRegionControl",
		props: { custom: { type: Object, required: true } },
		setup(props) {
			return () =>
				h("div", { class: "mb-3 max-w-xs", "data-test": "demo-region" }, [
					h(
						"label",
						{ class: "block text-[11px] font-medium text-ink-700 mb-1" },
						__("Region (demo extension)")
					),
					h("input", {
						class: "w-full border border-ink-200 px-2 py-1 text-sm",
						style: "border-radius: 6px",
						value: props.custom.demo_region || "",
						onInput: (e) => (props.custom.demo_region = e.target.value),
					}),
				]);
		},
	};
	// The same control on several bespoke forms: each one that adopts useExtensionFields works.
	for (const doctype of [
		"Quotation",
		"Project",
		"Task",
		"Work Package",
		"Subcontractor Work Order",
		"Subcontractor Bill",
		"Machinery",
		"Machinery Usage",
		"Scope Change Order",
		"Stage Planning",
		"Task Progress Entry",
		"BuildSuite Tenders",
		"Crew",
		"Field Attendance",
		"Employee",
		"Supplier",
		"Stock Entry",
		"Measurement Book",
		"Assembly",
		"Estimate Template",
	]) {
		sdk.doctype(doctype).on({
			fields: ["demo_region"],
			listColumns: [{ field: "demo_region", label: "Region" }],
		});
		sdk.slots.add(`form.${doctype}.top`, RegionControl);
	}

	// 8d. A form of another DocType shown on a screen (the Task page's dependency dialog) has its own scope:
	//     rules, field errors and hooks registered for "Task Depends On" apply inside it.
	sdk.doctype("Task Depends On").on({
		fieldRules: { lag: { label: "Lag in days (demo)" } },
		beforeSave(payload) {
			if (Number(payload.lag) > 100) {
				throw new sdk.FieldErrors({ lag: "The demo extension caps a lag at 100 days." });
			}
		},
	});

	// 8a. List extras (SDK 1.6): the Region column above is also a sort option on lists that page on
	//     the server, and an extension can offer a one-click preset filter above a doctype's list.
	sdk.doctype("Project").on({
		listFilters: [{ label: "Has region", filters: [["demo_region", "is", "set"]] }],
	});

	// 8b. Section anchors: any DeskSection with an id offers form.<DocType>.before.<id> and
	//     .after.<id>, so a component can sit between Core's sections with no change to the view.
	const marker = (id) => ({
		name: `DemoAnchor_${id.replace(/\W/g, "_")}`,
		setup: () => () => h("div", { "data-test": `demo-anchor-${id}`, class: "text-xs" }, id),
	});
	sdk.slots.add("form.Quotation.before.terms", marker("before-terms"));
	sdk.slots.add("form.Quotation.after.items", marker("after-items"));

	// 8c. Field rules (SDK 1.6) on the Estimate Template form: change how Core's own fields behave,
	//     put a component beside one field, and put a message under a field from beforeSave.
	sdk.doctype("Estimate Template").on({
		fieldRules: {
			// label and hint, and required only for codes starting REQ- (a rule may depend on the
			// form: ctx.form is the form's own model)
			description: (ctx) => ({
				label: "What this template is for",
				hint: "Demo extension rule",
				required: String(ctx.form.templateCode || "").startsWith("REQ-"),
			}),
			// hide: refused for a field Core requires (template_code, template_name)
			project_type: { hidden: true },
			// read-only while the name says so
			template_code: (ctx) => ({ readOnly: ctx.form.templateName === "LOCK-CODE" }),
		},
		beforeSave(payload) {
			if ((payload.template_name || "").includes("DEMO-BAD-NAME")) {
				throw new sdk.FieldErrors({
					template_name: "The demo extension refuses this name.",
				});
			}
		},
	});
	sdk.slots.add(
		"form.Estimate Template.after.field.template_name",
		marker("after-template-name")
	);

	// 9. A slot on a bespoke page that does not use DeskPage (the Home page): every route has
	//    page.<route name>.top / .bottom, provided by the app shell.
	sdk.slots.add("page.app-home.top", {
		name: "DemoHomeNotice",
		setup() {
			return () =>
				h(
					"div",
					{
						class: "mb-3 px-3 py-2 text-xs border border-ink-200 bg-ink-50 text-ink-700",
						style: "border-radius: 6px",
						"data-test": "demo-home-notice",
					},
					__("Added to the Home page by the demo extension (slot page.app-home.top).")
				);
		},
	});

	// 10. Side panel items (SDK 1.7). The first sits in the leading group between My Work and
	//     Insights, with a badge. The second points at an admin-only Core page, so it shows only for
	//     people who can open that page. The third points at a route that does not exist, so it
	//     never shows.
	sdk.nav.add({
		key: "demo",
		label: __("Demo extension"),
		icon: "puzzle",
		to: "/demo-extension",
		order: 20,
		badge: async () => 3,
	});
	sdk.nav.add({
		key: "demo-admin",
		label: __("Demo admin tools"),
		icon: "wrench",
		to: "/settings/personas", // meta.requiresAdmin
		group: "workspaces",
	});
	sdk.nav.add({ key: "demo-missing", label: __("Demo missing page"), to: "/demo-no-such-page" });

	// 11. An app-wide component (SDK 1.7): mounted once by the shell, outside every page. It counts
	//     the pages it has seen, which proves it stays mounted across navigation.
	sdk.slots.add("shell.overlay", {
		name: "DemoOverlay",
		props: { routeName: { type: String, default: "" } },
		setup(props) {
			const { ref, watch } = sdk.vue;
			const seen = ref(1);
			watch(
				() => props.routeName,
				() => seen.value++
			);
			return () =>
				h(
					"div",
					{
						// Position inline: a plain-JS extension only has the utility classes Core's
						// own build happens to use.
						class: "px-2 py-1 text-[10px] border border-ink-200 bg-white text-ink-600",
						style: "position: fixed; right: 12px; bottom: 12px; z-index: 45; border-radius: 6px",
						"data-test": "demo-overlay",
						"data-pages": String(seen.value),
					},
					`${props.routeName} · ${seen.value}`
				);
		},
	});

	// 7. A component that throws while rendering — switched on from the browser console to show that
	//    a failing extension is contained: localStorage.buildsuite_demo_break = "1", then reload.
	let breakIt = false;
	try {
		breakIt = window.localStorage.getItem("buildsuite_demo_break") === "1";
	} catch {
		/* storage unavailable */
	}
	if (breakIt) {
		sdk.slots.add("page.settings.bottom", {
			name: "DemoExtensionBroken",
			setup() {
				return () => {
					throw new Error("demo extension: deliberately broken component");
				};
			},
		});
	}
}

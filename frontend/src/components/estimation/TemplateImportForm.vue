<script setup>
// Pick an estimate template, say its name, size and copies, and see what it adds. Used by "Import
// from Template" on a BOQ and by "New BOQ".
//
// v-model is { templateId, options }; `plan` (v-model:plan) is the server's plan for them, null
// while it is being worked out, so the button that writes it waits for the figures on screen.
import { computed, onBeforeUnmount, ref, watch } from "vue";
import ChoiceCards from "@/components/desk/ChoiceCards.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import { useDocTypeList } from "@/composables/useDocTypeList";
import { estimateTemplatePreview } from "@/utils/boqApi";
import {
	defaultImportOptions,
	MEASURE_FIELDS,
	templateMeasure,
	templateMeasureLabel,
} from "@/utils/estimateTemplate";
import { fmtINR, fmtNumber } from "@/utils/format";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

const props = defineProps({
	modelValue: { type: Object, required: true },
	plan: { type: Object, default: null },
	// The project's category, to put the templates made for it first.
	projectCategory: { type: String, default: "" },
	boqId: { type: String, default: "" },
});
const emit = defineEmits(["update:modelValue", "update:plan"]);

const templatesRes = useDocTypeList("Estimate Template", {
	fields: ["name", "template_name", "description", "project_category", ...MEASURE_FIELDS],
	filters: [
		["enabled", "=", 1],
		["row_count", ">", 0],
	],
	orderBy: "template_name asc",
	pageLength: 500,
});
const templates = computed(() => templatesRes.data || []);
const options = computed(() => {
	const group = (t) => {
		if (!t.project_category) return __("Any project");
		if (!props.projectCategory) return __(t.project_category);
		return t.project_category === props.projectCategory
			? __("For {0}", [__(t.project_category)])
			: __("Other project categories");
	};
	const rank = (t) =>
		!t.project_category ? 1 : t.project_category === props.projectCategory ? 0 : 2;
	return [...templates.value]
		.sort((a, b) => rank(a) - rank(b))
		.map((t) => ({
			value: t.name,
			label: t.template_name,
			hint: templateMeasureLabel(t),
			group: group(t),
		}));
});
const tpl = computed(() => templates.value.find((t) => t.name === props.modelValue.templateId));
const measure = computed(() => templateMeasure(tpl.value));
const opts = computed(() => props.modelValue.options || {});
const unit = computed(() =>
	String(opts.value.unit_name || measure.value.unit || __("Unit"))
		.trim()
		.toLowerCase()
);

function pick(id) {
	const t = templates.value.find((x) => x.name === id);
	emit("update:modelValue", { templateId: id, options: defaultImportOptions(t) });
}
const set = (patch) =>
	emit("update:modelValue", { ...props.modelValue, options: { ...opts.value, ...patch } });

// ---- the plan, worked out on the server a moment after the last change
const shownPlan = ref(null); // stays on screen, faded, while the next one is worked out
const error = ref("");
let timer;
let asked = 0;
watch(
	() => JSON.stringify([props.modelValue.templateId, opts.value]),
	(now, before) => {
		clearTimeout(timer);
		emit("update:plan", null);
		const changedTemplate = !before || JSON.parse(before)[0] !== props.modelValue.templateId;
		if (changedTemplate) shownPlan.value = null;
		if (!props.modelValue.templateId) return;
		timer = setTimeout(loadPlan, changedTemplate ? 0 : 300);
	},
	{ immediate: true }
);
onBeforeUnmount(() => clearTimeout(timer));
async function loadPlan() {
	const no = ++asked;
	try {
		const plan = await estimateTemplatePreview(
			props.modelValue.templateId,
			opts.value,
			props.boqId
		);
		if (no !== asked) return;
		error.value = "";
		shownPlan.value = plan;
		emit("update:plan", plan);
	} catch (err) {
		if (no === asked)
			error.value =
				parseFrappeError(err).summary ?? __("Could not load the template preview");
	}
}

const combined = computed(() => measure.value.by === "Unit" && opts.value.mode === "combined");
const separate = computed(() => measure.value.by === "Unit" && !combined.value);
// Separate copies are all the same, so one is shown, under the template's own groups.
const shownGroups = computed(() => {
	const groups = shownPlan.value?.groups || [];
	if (!groups.length || !separate.value) return groups;
	const byName = new Map();
	for (const l of groups[0].lines) {
		if (!byName.has(l.group_name)) byName.set(l.group_name, { name: l.group_name, lines: [] });
		byName.get(l.group_name).lines.push(l);
	}
	return [...byName.values()];
});
const copyNames = computed(() => {
	const names = (shownPlan.value?.groups || []).map((g) => g.name);
	return (names.length > 6 ? [...names.slice(0, 4), "…", names.at(-1)] : names).join(", ");
});
const GRID = "grid-template-columns: minmax(180px, 1fr) 70px 90px 100px 120px";
</script>

<template>
	<div class="space-y-4" data-test="template-import">
		<DeskField :label="__('Template')" required>
			<DeskSearchableSelect
				:model-value="modelValue.templateId"
				:options="options"
				:placeholder="__('Pick a template…')"
				:search-placeholder="__('Search templates…')"
				@update:model-value="pick"
			/>
		</DeskField>
		<p v-if="!templatesRes.loading && !templates.length" class="text-xs text-ink-600">
			{{ __("No template has lines yet.") }}
			<DeskLink to="/estimate-template">{{ __("Open Estimate Templates") }}</DeskLink>
		</p>

		<template v-if="tpl">
			<p v-if="tpl.description" class="text-xs text-ink-600 leading-relaxed">
				{{ tpl.description }}
			</p>
			<div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
				<template v-if="measure.by === 'Unit'">
					<DeskField :label="__('Each copy is called')" required>
						<DeskInput
							:model-value="opts.unit_name"
							data-test="import-unit"
							@update:model-value="(v) => set({ unit_name: v })"
						/>
					</DeskField>
					<DeskField
						:label="__('Numbered')"
						:hint="__('Leave both empty to add one copy with just that name.')"
					>
						<div class="flex items-center gap-2">
							<DeskInput
								type="number"
								step="1"
								:model-value="opts.from_no"
								:aria-label="__('From')"
								data-test="import-from"
								@update:model-value="(v) => set({ from_no: v })"
							/>
							<span class="text-xs text-ink-500">{{ __("to") }}</span>
							<DeskInput
								type="number"
								step="1"
								:model-value="opts.to_no"
								:aria-label="__('To')"
								data-test="import-to"
								@update:model-value="(v) => set({ to_no: v })"
							/>
						</div>
					</DeskField>
				</template>
				<DeskField
					v-if="measure.sized"
					:label="
						measure.by === 'Unit'
							? __('Size of one {0} ({1})', [unit, __(measure.uom)])
							: __('Size ({0})', [__(measure.uom)])
					"
					required
					:hint="
						__('The template is for {0} {1}.', [
							fmtNumber(measure.size),
							__(measure.uom),
						])
					"
				>
					<DeskInput
						type="number"
						:min="0"
						step="any"
						:model-value="opts.size"
						data-test="import-size"
						@update:model-value="(v) => set({ size: v })"
					/>
				</DeskField>
				<DeskField
					:label="__('Name in the BOQ')"
					:hint="__('Optional. Goes in front of every group, such as Tower A.')"
				>
					<DeskInput
						:model-value="opts.name"
						:placeholder="__('e.g. Tower A')"
						data-test="import-name"
						@update:model-value="(v) => set({ name: v })"
					/>
				</DeskField>
			</div>

			<ChoiceCards
				v-if="measure.by === 'Unit' && shownPlan?.copies > 1"
				:label="__('How to add the copies')"
				:model-value="opts.mode"
				:options="[
					{
						key: 'separate',
						label: __('Separate'),
						sub: __(
							'One group per {0}. Each can be its own work package, tracked and claimed on its own.',
							[unit]
						),
					},
					{
						key: 'combined',
						label: __('Combined'),
						sub: __('One set of lines, with the quantities × {0}.', [
							shownPlan.copies,
						]),
					},
				]"
				@update:model-value="(v) => set({ mode: v })"
			/>

			<p
				v-if="error || shownPlan?.issue"
				class="text-xs text-danger-700"
				data-test="import-issue"
			>
				{{ error || shownPlan.issue }}
			</p>
			<p
				v-else-if="shownPlan?.note"
				class="text-xs text-ink-700 bg-warning-50 border border-warning-200 px-3 py-2"
				style="border-radius: 6px"
			>
				{{ shownPlan.note }}
			</p>

			<p v-if="!shownPlan && !error" class="text-xs text-ink-500 py-4 text-center">
				{{ __("Loading preview…") }}
			</p>
			<div
				v-else-if="shownGroups.length"
				class="border border-ink-200 overflow-hidden transition-opacity"
				:class="plan ? '' : 'opacity-60'"
				style="border-radius: 8px"
			>
				<div
					class="px-3 py-2 bg-ink-50 border-b border-ink-200 flex flex-wrap items-center justify-between gap-x-6 gap-y-1"
					data-test="import-summary"
				>
					<div class="text-xs text-ink-700">
						{{
							__("Adds {0} groups and {1} lines", [
								shownPlan.groups.length,
								shownPlan.lines,
							])
						}}<template v-if="separate"
							>: <span class="text-ink-900">{{ copyNames }}</span></template
						>
					</div>
					<div
						class="flex flex-wrap items-baseline gap-x-4 text-xs text-ink-600 tabular-nums"
					>
						<span v-if="shownPlan.per_size !== null">{{
							__("{0} per {1}", [fmtINR(shownPlan.per_size), __(measure.uom)])
						}}</span>
						<span v-if="shownPlan.copies > 1">{{
							__("{0} per {1}", [fmtINR(shownPlan.per_copy), unit])
						}}</span>
						<span class="text-sm font-semibold text-ink-900">{{
							fmtINR(shownPlan.total)
						}}</span>
					</div>
				</div>
				<div class="overflow-x-auto">
					<div style="min-width: 600px">
						<div
							class="grid border-b border-ink-100 text-[10px] uppercase tracking-wider text-ink-500 font-medium"
							:style="GRID"
						>
							<div class="px-3 py-1.5">
								{{ separate ? __("One {0}", [unit]) : __("Item") }}
							</div>
							<div class="px-2 py-1.5">{{ __("Unit") }}</div>
							<div class="px-2 py-1.5 text-end">{{ __("Qty") }}</div>
							<div class="px-2 py-1.5 text-end">{{ __("Rate") }}</div>
							<div class="px-3 py-1.5 text-end">{{ __("Amount") }}</div>
						</div>
						<template v-for="g in shownGroups" :key="g.name">
							<div
								class="px-3 py-1.5 bg-ink-50 border-b border-ink-100 text-xs font-semibold text-ink-900"
							>
								{{ g.name }}
							</div>
							<div
								v-for="(l, i) in g.lines"
								:key="i"
								class="grid items-center text-xs border-b border-ink-100 last:border-b-0"
								:style="GRID"
							>
								<div class="px-3 py-1.5 min-w-0">
									<span class="text-ink-900">{{ l.description }}</span>
									<span
										v-if="measure.sized && !l.scales"
										class="ms-1.5 text-[10px] px-1.5 py-0.5 rounded-full bg-ink-100 text-ink-600"
										>{{ __("Fixed") }}</span
									>
								</div>
								<div class="px-2 py-1.5 text-ink-700">{{ __(l.unit) }}</div>
								<div class="px-2 py-1.5 text-end tabular-nums text-ink-900">
									{{ fmtNumber(l.qty) }}
								</div>
								<div class="px-2 py-1.5 text-end tabular-nums text-ink-700">
									{{ fmtINR(l.rate) }}
								</div>
								<div class="px-3 py-1.5 text-end tabular-nums text-ink-900">
									{{ fmtINR(l.amount) }}
								</div>
							</div>
						</template>
					</div>
				</div>
			</div>
		</template>
	</div>
</template>

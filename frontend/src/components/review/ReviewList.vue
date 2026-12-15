<script setup>
// The Review queue as rows (prototype V3, S484). Full width, each row shows what was checked beside
// it, up to three checks with the ones to decide first; narrowed to a column when an item is open
// (`compact`). Clean items that the user may approve can be picked for "Approve clean".
import { __ } from "@/utils/translate";

const props = defineProps({
	items: { type: Array, default: () => [] },
	scope: { type: String, default: "mine" }, // mine | others | done
	selectedKey: { type: String, default: null },
	compact: { type: Boolean, default: false },
	picked: { type: Object, default: () => new Set() },
});
const emit = defineEmits(["select", "pick"]);

const PREVIEW = 3;
const previewChecks = (it) =>
	[...it.checks.filter((c) => !c.ok), ...it.checks.filter((c) => c.ok)].slice(0, PREVIEW);
const pickable = (it) => props.scope === "mine" && it.clean && it.actions?.approve;
</script>

<template>
	<div>
		<div
			v-for="it in items"
			:key="it.key"
			class="flex items-start gap-2.5 px-4 sm:px-6 py-3 border-b border-ink-100 cursor-pointer"
			:class="[
				compact ? 'lg:px-4' : '',
				selectedKey === it.key ? 'bg-brand-50' : 'hover:bg-ink-50',
			]"
			:data-test="`review-row-${it.key}`"
			@click="emit('select', it)"
		>
			<input
				v-if="pickable(it)"
				type="checkbox"
				class="mt-1 w-4 h-4 accent-brand-600 shrink-0"
				:checked="picked.has(it.key)"
				:aria-label="__('Pick {0}', [it.name])"
				@click.stop
				@change="emit('pick', it)"
			/>
			<span v-else class="w-4 shrink-0"></span>
			<div class="min-w-0 flex-1">
				<div class="text-sm font-medium text-ink-900 truncate">
					<bdi>{{ it.title }}</bdi>
				</div>
				<div class="text-[11px] text-ink-500 truncate">
					{{ it.kind_label }} · {{ it.name
					}}<template v-if="it.project_name"> · {{ it.project_name }}</template>
				</div>
				<div v-if="it.from_name" class="text-[11px] text-ink-500 truncate">
					{{ __("from {0}", [it.from_name]) }}
				</div>
				<div class="mt-1.5 flex flex-wrap gap-1.5">
					<span
						v-if="scope === 'mine'"
						class="text-[10px] font-medium rounded-full px-2 py-0.5"
						:class="
							it.clean
								? 'bg-success-50 text-success-700'
								: 'bg-warning-50 text-warning-700'
						"
						>{{ it.clean ? __("Clean") : __("{0} to decide", [it.to_decide]) }}</span
					>
					<span
						v-else-if="it.sub"
						class="text-[10px] rounded-full px-2 py-0.5 bg-ink-100 text-ink-700"
						>{{ it.sub }}</span
					>
					<span
						v-if="it.urgent"
						class="text-[10px] font-medium rounded-full px-2 py-0.5 border border-danger-200 text-danger-700"
						>{{ __("Urgent") }}</span
					>
				</div>
				<ul v-if="!compact && it.checks.length" class="md:hidden mt-2 space-y-0.5">
					<li
						v-for="(c, ci) in previewChecks(it)"
						:key="ci"
						class="flex items-start gap-1.5 text-[11px]"
						:class="c.ok ? 'text-ink-500' : 'text-ink-800'"
					>
						<span
							class="mt-1 w-1.5 h-1.5 rounded-full shrink-0"
							:class="c.ok ? 'bg-success-500' : 'bg-warning-500'"
						></span
						>{{ c.text }}
					</li>
				</ul>
			</div>
			<div
				v-if="!compact && scope === 'mine'"
				class="hidden md:block w-[42%] max-w-md shrink-0"
			>
				<div class="text-[10px] uppercase tracking-wider text-ink-400 mb-1">
					{{ __("Checked") }}
				</div>
				<ul v-if="it.checks.length" class="space-y-0.5">
					<li
						v-for="(c, ci) in previewChecks(it)"
						:key="ci"
						class="flex items-start gap-1.5 text-xs"
						:class="c.ok ? 'text-ink-500' : 'text-ink-800'"
					>
						<span
							class="mt-1.5 w-1.5 h-1.5 rounded-full shrink-0"
							:class="c.ok ? 'bg-success-500' : 'bg-warning-500'"
						></span>
						<span class="min-w-0">{{ c.text }}</span>
					</li>
					<li v-if="it.checks.length > PREVIEW" class="text-[11px] text-ink-400 ps-3">
						{{ __("and {0} more", [it.checks.length - PREVIEW]) }}
					</li>
				</ul>
				<div v-else class="text-xs text-ink-500">
					{{ __("Nothing to check: decide on the record.") }}
				</div>
			</div>
			<span
				v-if="!compact"
				class="hidden md:inline shrink-0 self-center text-xs font-medium text-brand-700"
				>{{ __("Open") }}</span
			>
		</div>
	</div>
</template>

<script setup>
// One day on site: what slipped, what moved with its photos, who was there, what came in and what
// was used. Used by the diary and by the calendar's picked day. `kind` narrows it to one filter.
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import UserAvatar from "@/components/UserAvatar.vue";
import WorkspaceIcon from "@/components/WorkspaceIcon.vue";
import { fmtCurrency, fmtNumber } from "@/utils/format";
import { asLightboxItem, countDays } from "@/utils/siteDiary";
import { __ } from "@/utils/translate";

const props = defineProps({
	day: { type: Object, required: true },
	kind: { type: String, default: "" },
	// Sub-project names by id, when the page covers more than one project.
	projectNames: { type: Object, default: () => ({}) },
	// Room for people and materials beside the progress, not under it.
	wide: { type: Boolean, default: false },
});
const emit = defineEmits(["photo"]);

const LIMIT = 4;
const all = ref(false);
const cut = (list) => (all.value ? list : list.slice(0, LIMIT));
const show = (k) => !props.kind || props.kind === k;
const qty = (n) => fmtNumber(Math.round((Number(n) || 0) * 100) / 100);
const pct = (n) => `${Math.round(Number(n) || 0)}%`;

const photos = computed(() => props.day.moves.flatMap((m) => m.photos).map(asLightboxItem));
function openPhoto(p) {
	const index = photos.value.findIndex((x) => x.name === p.name);
	emit("photo", { items: photos.value, index });
}
const blockers = computed(() => props.day.moves.filter((m) => m.blocker));
const lateFinish = computed(() => props.day.finished.filter((f) => f.days_late));
const missed = computed(() =>
	props.day.stages.filter((s) => s.kind === "end" && s.pct !== null && s.pct < 100)
);
const otherStages = computed(() => props.day.stages.filter((s) => !missed.value.includes(s)));
const received = computed(() =>
	props.day.deliveries.flatMap((r) =>
		r.items.map((i) => ({
			...i,
			receipt: r.name,
			supplier: r.supplier_name || r.supplier,
			returned: i.qty < 0,
		}))
	)
);
const used = computed(() => {
	const byItem = new Map();
	for (const issue of props.day.used)
		for (const i of issue.items) {
			const key = `${i.item_code}|${i.uom}`;
			if (!byItem.has(key)) byItem.set(key, { ...i, qty: 0, issue: issue.name });
			byItem.get(key).qty += Number(i.qty) || 0;
		}
	return [...byItem.values()];
});
const people = computed(() => {
	const l = props.day.labour;
	if (!l) return "";
	return l.total === 1 ? __("1 person on site") : __("{0} people on site", [l.total]);
});
const peopleNote = computed(() => {
	const l = props.day.labour;
	if (!l) return "";
	if (l.reported) return __("as reported with the progress updates");
	const parts = [];
	if (l.own && l.subcontract)
		parts.push(__("{0} own, {1} from subcontractors", [l.own, l.subcontract]));
	else if (l.subcontract) parts.push(__("from subcontractors"));
	if (l.ot_hours) parts.push(__("{0} h overtime", [qty(l.ot_hours)]));
	return parts.join(", ");
});

const hasPeople = computed(() => show("labour") && !!props.day.labour);
const hasPurchases = computed(
	() => show("purchases") && received.value.length + props.day.orders.length > 0
);
const hasUsed = computed(() => show("used") && used.value.length + props.day.machines.length > 0);
const hasSide = computed(() => hasPeople.value || hasPurchases.value || hasUsed.value);
const beside = computed(
	() => props.wide && !props.kind && hasSide.value && props.day.moves.length > 0
);
const over = (list) => Math.max(0, list.length - LIMIT);
const hidden = computed(
	() =>
		(show("purchases") ? over(received.value) + over(props.day.orders) : 0) +
		(show("used") ? over(used.value) + over(props.day.machines) : 0) +
		(show("delays") ? over(props.day.due) : 0)
);
</script>

<template>
	<div class="space-y-3.5" :data-test="`site-day-${day.date}`">
		<!-- What slipped comes first: it is what the reader is looking for. -->
		<div
			v-if="
				show('delays') &&
				(blockers.length || day.due.length || lateFinish.length || missed.length)
			"
			class="space-y-1.5 text-xs text-ink-800 leading-relaxed"
		>
			<div v-for="m in blockers" :key="`b-${m.entry}`" class="flex items-start gap-2">
				<span
					class="px-1.5 py-0.5 rounded-full bg-danger-50 text-danger-700 font-medium shrink-0"
					>{{ __("Blocked") }}</span
				>
				<span>
					<RouterLink :to="`/tasks/${m.task}`" class="font-medium hover:underline">{{
						m.subject
					}}</RouterLink
					><template v-if="m.blocker_detail">: {{ m.blocker_detail }}</template>
				</span>
			</div>
			<div v-for="s in missed" :key="`s-${s.stage}`" class="flex items-start gap-2">
				<span
					class="px-1.5 py-0.5 rounded-full bg-warning-50 text-warning-700 font-medium shrink-0"
					>{{ __("Stage due") }}</span
				>
				<span>{{
					__("{0} was planned to finish on this day and was {1} done", [
						s.stage_name,
						pct(s.pct),
					])
				}}</span>
			</div>
			<div v-for="d in cut(day.due)" :key="`d-${d.task}`" class="flex items-start gap-2">
				<span
					class="px-1.5 py-0.5 rounded-full bg-warning-50 text-warning-700 font-medium shrink-0"
					>{{ __("Due") }}</span
				>
				<RouterLink :to="`/tasks/${d.task}`" class="hover:underline">{{
					__("{0} was planned to finish on this day and was {1} done", [
						d.subject,
						pct(d.pct),
					])
				}}</RouterLink>
			</div>
			<div v-for="f in lateFinish" :key="`f-${f.task}`" class="flex items-start gap-2">
				<span
					class="px-1.5 py-0.5 rounded-full bg-warning-50 text-warning-700 font-medium shrink-0"
					>{{ __("Late") }}</span
				>
				<span>{{
					__("{0} finished {1} after its planned date", [
						f.subject,
						countDays(f.days_late),
					])
				}}</span>
			</div>
		</div>

		<div
			:class="
				beside
					? 'grid gap-x-8 gap-y-3.5 xl:grid-cols-[minmax(0,1fr)_19rem]'
					: 'space-y-3.5'
			"
		>
			<!-- Progress, with the photos taken for it -->
			<div v-if="show('progress') && day.moves.length" class="space-y-3">
				<div v-for="m in day.moves" :key="m.entry">
					<div class="flex items-start justify-between gap-3">
						<div class="min-w-0">
							<RouterLink
								:to="`/tasks/${m.task}`"
								class="text-sm font-medium text-ink-900 hover:underline"
								>{{ m.subject }}</RouterLink
							>
							<div v-if="projectNames[m.project]" class="text-[11px] text-ink-500">
								{{ projectNames[m.project] }}
							</div>
						</div>
						<div class="text-end shrink-0 tabular-nums">
							<div class="text-sm font-semibold text-ink-900">
								<span v-if="m.from !== m.to" class="font-normal text-ink-500"
									>{{ pct(m.from) }}
									<span class="bidi-arrow">→</span>
								</span>
								{{ pct(m.to) }}
							</div>
							<div v-if="m.qty !== null" class="text-[11px] text-ink-500">
								{{ __("{0} {1} so far", [qty(m.qty), __(m.uom)]) }}
							</div>
						</div>
					</div>
					<p
						v-if="m.narrative"
						class="text-xs text-ink-600 mt-0.5 leading-relaxed max-w-[70ch]"
					>
						{{ m.narrative }}
					</p>
					<div
						v-if="m.photos.length"
						class="grid grid-cols-2 sm:flex sm:flex-wrap gap-2 mt-2"
					>
						<button
							v-for="p in m.photos"
							:key="p.name"
							type="button"
							class="block overflow-hidden rounded-md bg-ink-100 focus-visible:ring-2 focus-visible:ring-brand-600"
							:class="m.photos.length === 1 ? 'col-span-2' : ''"
							:aria-label="__('Photo: {0}', [m.subject])"
							@click="openPhoto(p)"
						>
							<img
								:src="p.file_url"
								:alt="m.subject"
								loading="lazy"
								class="h-40 w-full sm:h-36 sm:w-52 object-cover hover:opacity-90"
							/>
						</button>
					</div>
					<div class="flex items-center gap-2 mt-1.5 text-[11px] text-ink-500">
						<UserAvatar :user-id="m.owner" :show-name="true" size="xs" />
						<span v-if="m.weather">{{ __(m.weather) }}</span>
					</div>
				</div>
			</div>

			<div v-if="hasSide" class="space-y-3.5 text-xs">
				<div v-if="hasPeople" class="flex items-start gap-2.5">
					<WorkspaceIcon
						slug="users-round"
						:size="15"
						class="text-ink-400 mt-0.5 shrink-0"
					/>
					<div class="leading-relaxed">
						<span class="font-medium text-ink-900">{{ people }}</span>
						<span v-if="peopleNote" class="text-ink-600"> ({{ peopleNote }})</span>
						<div v-if="day.labour.trades.length" class="text-ink-500">
							{{
								day.labour.trades
									.map(
										(t) => `${t.count} ${t.trade ? __(t.trade) : __("Other")}`
									)
									.join(" · ")
							}}
						</div>
					</div>
				</div>

				<div v-if="hasPurchases" class="flex items-start gap-2.5">
					<WorkspaceIcon
						slug="procurement"
						:size="15"
						class="text-ink-400 mt-0.5 shrink-0"
					/>
					<div class="min-w-0 flex-1 space-y-1">
						<div
							v-for="(l, i) in cut(received)"
							:key="`r-${i}`"
							class="flex items-baseline justify-between gap-3"
						>
							<RouterLink
								:to="`/procurement/receipts/${l.receipt}`"
								class="text-ink-800 min-w-0 hover:underline"
							>
								<span class="text-ink-500">{{
									l.returned ? __("Returned") : __("Received")
								}}</span>
								{{ l.item_name || l.item_code }}, {{ qty(Math.abs(l.qty)) }}
								{{ __(l.uom) }}
								<span class="text-ink-500">{{ l.supplier }}</span>
							</RouterLink>
							<span class="tabular-nums text-ink-700 shrink-0">{{
								fmtCurrency(l.amount)
							}}</span>
						</div>
						<div
							v-for="o in cut(day.orders)"
							:key="o.name"
							class="flex items-baseline justify-between gap-3"
						>
							<RouterLink
								:to="`/procurement/purchase-orders/${o.name}`"
								class="text-ink-800 min-w-0 hover:underline"
							>
								<span class="text-ink-500">{{ __("Ordered") }}</span>
								{{
									o.item_count === 1
										? __("1 item")
										: __("{0} items", [o.item_count])
								}}
								<span class="text-ink-500">{{
									o.supplier_name || o.supplier
								}}</span>
							</RouterLink>
							<span class="tabular-nums text-ink-700 shrink-0">{{
								fmtCurrency(o.amount)
							}}</span>
						</div>
					</div>
				</div>

				<div v-if="hasUsed" class="flex items-start gap-2.5">
					<WorkspaceIcon slug="stock" :size="15" class="text-ink-400 mt-0.5 shrink-0" />
					<div class="min-w-0 space-y-1 text-ink-800">
						<div v-for="u in cut(used)" :key="`${u.item_code}-${u.uom}`">
							<RouterLink
								:to="`/material-consumption/${u.issue}`"
								class="hover:underline"
							>
								<span class="text-ink-500">{{ __("Used") }}</span>
								{{ u.item_name || u.item_code }}, {{ qty(u.qty) }}
								{{ __(u.uom) }}
							</RouterLink>
						</div>
						<div v-for="m in cut(day.machines)" :key="m.name">
							<span class="text-ink-500">{{ __("Machine") }}</span>
							{{ m.machinery_name || m.machine }}, {{ qty(m.quantity) }}
							{{ __(m.unit) }}
						</div>
					</div>
				</div>
			</div>
		</div>

		<div v-if="!kind && otherStages.length" class="text-xs text-ink-600 space-y-0.5">
			<div v-for="s in otherStages" :key="`${s.kind}-${s.stage}`">
				{{
					s.kind === "start"
						? __("Planned start of {0}", [s.stage_name])
						: __("Planned finish of {0}", [s.stage_name])
				}}
			</div>
		</div>

		<button
			v-if="hidden && !all"
			type="button"
			class="text-xs text-brand-700 hover:underline"
			@click="all = true"
		>
			{{ __("Show {0} more", [hidden]) }}
		</button>
	</div>
</template>

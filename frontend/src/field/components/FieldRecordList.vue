<script setup>
// The "my entries" screen every Field form opens on (prototype SiteRecordList, S493/S494): what
// this person has already filed, newest first, and ONE way to start a new one, a fixed button at
// the bottom. The form is a separate screen (?new=1), so a past entry and a new one are never on
// the same page.
//
// rows: [{ key, headline, subs: [..], pill, pillClass, to? }] (a row with `to` opens it)
//
// Paged (usePagedList): pass total / has-more / loading-more and handle @more; the foot shows
// "Showing 20 of 134" and Load more. With `searchable`, v-model:search is a search box whose text
// the parent sends to the server, so it finds a match anywhere in the list.
//
// Filters: `filters` ([{ value, label }], "" is All) shows a row of chips, v-model:filter the chosen
// one; `sorts` ([{ value, label }]) a sort select, v-model:sort. The parent reloads from the server
// on a change, so they apply to the whole list, not the loaded page. A list of everything the
// person may read passes v-model:mine (a Boolean): a "Mine" chip before the status chips keeps the
// ones they raised, combined with the chosen status.
import { useRoute, useRouter } from "vue-router";
import FieldLoadMore from "./FieldLoadMore.vue";

defineProps({
	title: { type: String, required: true }, // "My material requests"
	rows: { type: Array, default: () => [] },
	newLabel: { type: String, required: true }, // "+ New material request"
	canCreate: { type: Boolean, default: true },
	blockNote: { type: String, default: "" }, // why there is no new one
	emptyTitle: { type: String, default: "" },
	emptyText: { type: String, default: "" },
	loading: { type: Boolean, default: false },
	total: { type: Number, default: 0 },
	hasMore: { type: Boolean, default: false },
	loadingMore: { type: Boolean, default: false },
	searchable: { type: Boolean, default: false },
	search: { type: String, default: "" },
	searchPlaceholder: { type: String, default: "" },
	filters: { type: Array, default: () => [] },
	filter: { type: String, default: "" },
	sorts: { type: Array, default: () => [] },
	sort: { type: String, default: "" },
	mine: { type: Boolean, default: null }, // null: no "Mine" chip
});
defineEmits(["more", "update:search", "update:filter", "update:sort", "update:mine"]);
const router = useRouter();
const route = useRoute();
function startNew() {
	router.push({ path: route.path, query: { ...route.query, new: "1" } });
}
</script>

<template>
	<div class="px-4 pt-4 field-page-pad" data-field-record-list>
		<slot name="top" />
		<input
			v-if="searchable"
			:value="search"
			type="search"
			autocomplete="off"
			:placeholder="searchPlaceholder || __('Search')"
			class="w-full h-12 px-4 mb-3 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
			data-field-list-search
			@input="$emit('update:search', $event.target.value)"
		/>
		<div
			v-if="filters.length || mine !== null"
			class="flex gap-2 overflow-x-auto -mx-4 px-4 pb-3 no-scrollbar"
			data-field-list-filters
		>
			<button
				v-if="mine !== null"
				type="button"
				class="h-9 px-3.5 rounded-full text-sm whitespace-nowrap border flex-shrink-0"
				:class="
					mine
						? 'bg-brand-600 border-brand-600 text-white'
						: 'bg-white border-ink-200 text-ink-700 active:bg-ink-50'
				"
				:aria-pressed="mine"
				data-field-list-mine
				@click="$emit('update:mine', !mine)"
			>
				{{ __("Mine") }}
			</button>
			<span v-if="mine !== null && filters.length" class="w-px bg-ink-200 flex-shrink-0" />
			<button
				v-for="f in filters"
				:key="f.value"
				type="button"
				class="h-9 px-3.5 rounded-full text-sm whitespace-nowrap border flex-shrink-0"
				:class="
					filter === f.value
						? 'bg-brand-600 border-brand-600 text-white'
						: 'bg-white border-ink-200 text-ink-700 active:bg-ink-50'
				"
				:aria-pressed="filter === f.value"
				@click="$emit('update:filter', f.value)"
			>
				{{ f.label }}
			</button>
		</div>
		<div class="flex items-center gap-2 mb-2 px-1">
			<p class="flex-1 text-[11px] uppercase tracking-wider text-ink-500 font-medium">
				{{ title }}
			</p>
			<select
				v-if="sorts.length"
				:value="sort"
				class="h-9 ps-2 pe-7 text-sm border border-ink-200 rounded-lg bg-white text-ink-700"
				:aria-label="__('Sort')"
				data-field-list-sort
				@change="$emit('update:sort', $event.target.value)"
			>
				<option v-for="o in sorts" :key="o.value" :value="o.value">{{ o.label }}</option>
			</select>
		</div>
		<p v-if="loading && !rows.length" class="text-sm text-ink-500 px-1">
			{{ __("Loading…") }}
		</p>
		<div v-else-if="rows.length" class="grid gap-2 md:grid-cols-2">
			<component
				:is="r.to ? 'button' : 'div'"
				v-for="r in rows"
				:key="r.key"
				:type="r.to ? 'button' : undefined"
				class="w-full text-start bg-white border border-ink-200 rounded-2xl px-4 py-3 flex items-start gap-3"
				:class="r.to ? 'active:bg-ink-50' : ''"
				data-field-record
				@click="r.to && router.push(r.to)"
			>
				<span class="flex-1 min-w-0">
					<span
						class="block text-base font-medium text-ink-900 leading-snug break-words"
						>{{ r.headline }}</span
					>
					<span
						v-for="(s, i) in (r.subs || []).filter(Boolean)"
						:key="i"
						class="block text-sm text-ink-500 mt-0.5 break-words"
						>{{ s }}</span
					>
				</span>
				<span
					v-if="r.pill"
					class="text-xs px-2.5 py-1 rounded-full whitespace-nowrap flex-shrink-0"
					:class="r.pillClass || 'bg-ink-100 text-ink-700'"
					>{{ r.pill }}</span
				>
			</component>
		</div>
		<p v-else-if="search.trim()" class="text-sm text-ink-500 px-1">
			{{ __("Nothing matches “{0}”.", [search.trim()]) }}
		</p>
		<p v-else-if="filter || mine" class="text-sm text-ink-500 px-1">
			{{ __("Nothing here with this filter.") }}
		</p>
		<div v-else class="bg-ink-50 rounded-2xl px-4 py-10 text-center">
			<p class="text-base font-medium text-ink-900">{{ emptyTitle || __("Nothing yet") }}</p>
			<p v-if="emptyText" class="mt-1 text-sm text-ink-600">{{ emptyText }}</p>
		</div>

		<FieldLoadMore
			v-if="rows.length"
			:shown="rows.length"
			:total="total"
			:has-more="hasMore"
			:loading="loadingMore"
			@more="$emit('more')"
		/>

		<div class="fixed bottom-0 inset-x-0 z-40">
			<div class="field-col bg-white border-t border-ink-200 field-action-bar">
				<p v-if="blockNote" class="text-sm text-ink-600 mb-2 px-1">{{ blockNote }}</p>
				<button
					v-if="canCreate"
					type="button"
					class="w-full h-12 rounded-xl bg-brand-600 text-white text-base font-semibold active:bg-brand-700"
					data-field-new
					@click="startNew"
				>
					{{ newLabel }}
				</button>
			</div>
		</div>
	</div>
</template>

<script setup>
// One money record in view mode (a petty cash request, an expense): the amount and its state on
// top, why it was sent back when it was, what it is for, the facts (project, dates, who), then the
// receipts. The record screen puts FieldRecordActions under it; this page clears that bottom bar.
//
// facts: [[label, value]] (empty values are left out); attachments: [{ name, file_url, file_name,
// can_remove }]. A receipt with can_remove has a Remove button (confirmed in a sheet); "removed"
// is emitted with the File's name once it is gone.
import { computed, ref } from "vue";
import FieldRemoveFileSheet from "./FieldRemoveFileSheet.vue";
import { fileHref } from "@/data/fieldDocumentsApi";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	loading: { type: Boolean, default: false },
	found: { type: Boolean, default: true },
	name: { type: String, default: "" },
	amount: { type: String, default: "" },
	pill: { type: String, default: "" },
	pillClass: { type: String, default: "" },
	description: { type: String, default: "" },
	sentBack: { type: Object, default: null }, // { reason, by_name, on }
	note: { type: String, default: "" }, // a neutral line under the header ("Awaiting verification")
	facts: { type: Array, default: () => [] },
	attachments: { type: Array, default: () => [] },
	attachmentsLabel: { type: String, default: "" },
});

const emit = defineEmits(["removed"]);
const removing = ref(null);
function onRemoved(name) {
	removing.value = null;
	emit("removed", name);
}

const shownFacts = computed(() => props.facts.filter(([, v]) => v));
const IMAGE = /\.(jpe?g|png|gif|webp|heic)(\?|$)/i;
const files = computed(() =>
	props.attachments
		.filter((a) => a?.file_url)
		.map((a) => ({
			file: a.name,
			url: fileHref(a.file_url),
			name: a.file_name || a.file_url.split("/").pop(),
			image: IMAGE.test(a.file_url),
			canRemove: !!a.can_remove && !!a.name,
		}))
);
</script>

<template>
	<div class="px-4 pt-4 field-page-pad" data-field-money-record>
		<p v-if="loading && !found" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
		<div v-else-if="!found" class="bg-ink-50 rounded-2xl px-4 py-10 text-center">
			<p class="text-base font-medium text-ink-900">{{ __("Not found") }}</p>
			<p class="mt-1 text-sm text-ink-600">
				{{ __("It may have been deleted, or it is not yours to open.") }}
			</p>
		</div>
		<template v-else>
			<p class="text-xs uppercase tracking-wider text-ink-500">{{ name }}</p>
			<div class="flex items-start gap-2 mt-1">
				<h2
					class="flex-1 min-w-0 text-3xl font-semibold text-ink-900 tabular-nums leading-tight"
					data-field-money-amount
				>
					{{ amount }}
				</h2>
				<span
					v-if="pill"
					class="mt-1.5 text-xs px-2.5 py-1 rounded-full whitespace-nowrap flex-shrink-0"
					:class="pillClass || 'bg-ink-100 text-ink-700'"
					data-field-money-state
					>{{ pill }}</span
				>
			</div>
			<p v-if="note" class="mt-1 text-sm text-ink-600">{{ note }}</p>

			<div
				v-if="sentBack"
				class="mt-3 bg-danger-50 rounded-2xl px-4 py-3 text-sm text-danger-700"
				data-field-money-sent-back
			>
				<p class="font-medium">
					{{
						sentBack.by_name
							? __("Sent back by {0} on {1}", [
									sentBack.by_name,
									fmtDate(sentBack.on),
							  ])
							: __("Sent back on {0}", [fmtDate(sentBack.on)])
					}}
				</p>
				<p class="mt-0.5 break-words">{{ sentBack.reason }}</p>
			</div>

			<p
				v-if="description"
				class="mt-4 text-base text-ink-900 break-words whitespace-pre-line"
				data-field-money-description
			>
				{{ description }}
			</p>

			<dl v-if="shownFacts.length" class="mt-4 bg-ink-50 rounded-2xl px-4 py-3 space-y-2">
				<div v-for="[k, v] in shownFacts" :key="k" class="flex gap-3 text-sm">
					<dt class="w-32 flex-shrink-0 text-ink-500">{{ k }}</dt>
					<dd class="flex-1 min-w-0 text-ink-900 font-medium break-words">{{ v }}</dd>
				</div>
			</dl>

			<slot />

			<template v-if="files.length">
				<p class="text-sm font-medium text-ink-700 mt-5 mb-2">
					{{ attachmentsLabel || __("Attachments") }}
				</p>
				<div class="grid grid-cols-2 gap-2" data-field-money-files>
					<div v-for="f in files" :key="f.url" class="relative">
						<a
							:href="f.url"
							target="_blank"
							rel="noopener"
							class="block border border-ink-200 rounded-2xl overflow-hidden bg-white active:bg-ink-50"
						>
							<img
								v-if="f.image"
								:src="f.url"
								:alt="f.name"
								class="w-full aspect-[4/3] object-cover bg-ink-50"
								loading="lazy"
							/>
							<span
								v-else
								class="flex items-center justify-center aspect-[4/3] bg-ink-50 text-sm text-ink-600 px-2 text-center break-all"
								>{{ f.name }}</span
							>
						</a>
						<button
							v-if="f.canRemove"
							type="button"
							class="absolute top-1.5 right-1.5 w-8 h-8 rounded-full bg-ink-900/70 text-white text-sm flex items-center justify-center"
							:aria-label="__('Remove {0}', [f.name])"
							data-field-money-file-remove
							@click="removing = { name: f.file, file_name: f.name }"
						>
							✕
						</button>
					</div>
				</div>
			</template>
		</template>
		<FieldRemoveFileSheet
			v-if="removing"
			:file="removing"
			@removed="onRemoved"
			@close="removing = null"
		/>
	</div>
</template>

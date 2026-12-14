<script setup>
// Shows attachment images full size, one at a time, with arrows to step through the set
// (prototype AttachmentLightbox, S442/S498). Esc or a click on the backdrop closes it; the arrow
// keys step. Items are native File rows: {name, file_name, file_url, owner, creation}. A private
// file loads through its /private/files url with the person's session, as everywhere else.
import { computed, onMounted, onBeforeUnmount } from "vue";
import UserAvatar from "@/components/UserAvatar.vue";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	items: { type: Array, required: true },
	index: { type: Number, default: 0 },
});
const emit = defineEmits(["update:index", "close"]);

const item = computed(() => props.items[props.index] || null);
function step(d) {
	if (!props.items.length) return;
	emit("update:index", (props.index + d + props.items.length) % props.items.length);
}
function onKey(e) {
	if (e.key === "Escape") emit("close");
	else if (e.key === "ArrowRight") step(1);
	else if (e.key === "ArrowLeft") step(-1);
}
onMounted(() => window.addEventListener("keydown", onKey));
onBeforeUnmount(() => window.removeEventListener("keydown", onKey));
function openInTab() {
	if (item.value?.file_url) window.open(item.value.file_url, "_blank", "noopener");
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="item"
			class="fixed inset-0 z-50 flex flex-col bg-ink-900/90"
			role="dialog"
			aria-modal="true"
			:aria-label="item.file_name"
			@click="emit('close')"
		>
			<div class="flex items-center justify-between gap-3 px-4 py-3 text-white" @click.stop>
				<div class="min-w-0">
					<div class="text-sm font-medium truncate">{{ item.file_name }}</div>
					<div class="text-[11px] text-ink-300 flex items-center gap-2 flex-wrap">
						<span>{{ fmtDate(item.creation) }}</span>
						<UserAvatar
							v-if="item.owner"
							:user-id="item.owner"
							:show-name="true"
							size="xs"
						/>
					</div>
				</div>
				<div class="flex items-center gap-2 shrink-0">
					<span class="text-[11px] text-ink-300 tabular-nums"
						>{{ index + 1 }} / {{ items.length }}</span
					>
					<button
						v-if="item.file_url"
						type="button"
						class="text-xs px-2.5 py-1 border border-ink-500 text-white hover:bg-ink-800"
						style="border-radius: 6px"
						@click="openInTab"
					>
						{{ __("Open in new tab") }}
					</button>
					<button
						type="button"
						class="text-xl leading-none px-2 text-ink-200 hover:text-white"
						:aria-label="__('Close')"
						@click="emit('close')"
					>
						&times;
					</button>
				</div>
			</div>
			<div class="flex-1 min-h-0 flex items-center justify-center gap-3 px-3 pb-6">
				<button
					v-if="items.length > 1"
					type="button"
					class="text-3xl text-ink-300 hover:text-white px-2"
					:aria-label="__('Previous')"
					@click.stop="step(-1)"
				>
					&#8249;
				</button>
				<img
					:src="item.file_url"
					:alt="item.file_name"
					class="max-h-full max-w-full object-contain bg-white"
					style="border-radius: 4px"
					@click.stop
				/>
				<button
					v-if="items.length > 1"
					type="button"
					class="text-3xl text-ink-300 hover:text-white px-2"
					:aria-label="__('Next')"
					@click.stop="step(1)"
				>
					&#8250;
				</button>
			</div>
		</div>
	</Teleport>
</template>

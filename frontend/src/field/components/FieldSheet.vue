<script setup>
// The Field app's bottom sheet (prototype SiteSheet): pickers, a reject reason. Slides up from the
// bottom of the app column, above the fixed submit bar. Tapping the backdrop closes it.
defineProps({
	title: { type: String, default: "" },
	sub: { type: String, default: "" },
	tall: { type: Boolean, default: false }, // a list that needs most of the screen
});
defineEmits(["close"]);
</script>

<template>
	<Teleport to="body">
		<div
			class="fixed inset-0 z-[60] flex items-end justify-center bg-ink-900/40"
			@click.self="$emit('close')"
		>
			<div
				class="field-sheet-col bg-white rounded-t-3xl flex flex-col shadow-lg"
				:class="tall ? 'h-[85vh]' : 'max-h-[85vh]'"
				role="dialog"
				aria-modal="true"
				@click.stop
			>
				<div class="flex justify-center pt-2.5 pb-1">
					<span class="w-10 h-1 rounded-full bg-ink-200"></span>
				</div>
				<header
					v-if="title"
					class="flex items-start gap-3 px-4 pb-3 border-b border-ink-100"
				>
					<div class="flex-1 min-w-0">
						<h2 class="text-base font-semibold text-ink-900">{{ title }}</h2>
						<p v-if="sub" class="text-sm text-ink-500 mt-0.5">{{ sub }}</p>
					</div>
					<button
						type="button"
						class="w-11 h-11 -mr-2 -mt-2 flex items-center justify-center rounded-xl text-ink-500 active:bg-ink-50"
						:aria-label="__('Close')"
						@click="$emit('close')"
					>
						<svg
							width="20"
							height="20"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
							aria-hidden="true"
						>
							<path d="M18 6 6 18M6 6l12 12" />
						</svg>
					</button>
				</header>
				<div class="flex-1 overflow-y-auto overscroll-contain">
					<slot />
				</div>
				<div v-if="$slots.footer" class="border-t border-ink-100 field-action-bar">
					<slot name="footer" />
				</div>
			</div>
		</div>
	</Teleport>
</template>

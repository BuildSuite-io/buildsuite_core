<script setup>
// The BOQ page's action-bar menu: "Create project…" (one click from an approved estimate) and the
// ⋯ overflow menu with every secondary action. The page runs the actions; this only raises them.
import { useRouter } from "vue-router";
import { usePermissions } from "@/composables/usePermissions";
import { __ } from "@/utils/translate";

defineProps({
	boq: { type: Object, required: true },
	baseBoq: { type: Object, default: null },
	menuOpen: { type: Boolean, default: false },
	compareMode: { type: Boolean, default: false },
	canCreateProjectHere: { type: Boolean, default: false },
	projectIsPrimary: { type: Boolean, default: false },
	canSetUpWork: { type: Boolean, default: false },
	hasProject: { type: Boolean, default: false },
	isEditable: { type: Boolean, default: false },
	isLocked: { type: Boolean, default: false },
});
const emit = defineEmits([
	"update:menuOpen",
	"update:compareMode",
	"export-csv",
	"revision",
	"import-template",
	"refresh-rates",
	"clone",
	"attach",
	"project",
	"delete",
]);
const router = useRouter();
const { canEdit, canDelete, canCreate } = usePermissions();
</script>

<template>
	<!-- Create project sits outside the overflow menu so it's one click from an
	     approved estimate; everything else collapses under ⋯. -->
	<button
		v-if="canCreateProjectHere && !projectIsPrimary"
		type="button"
		class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 rounded"
		@click="emit('project', 'create')"
	>
		{{ __("Create project…") }}
	</button>

	<div class="relative">
		<button
			type="button"
			class="text-xs px-2 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 rounded"
			:aria-label="__('Actions menu')"
			@click="emit('update:menuOpen', !menuOpen)"
		>
			⋯
		</button>
		<!-- click-away backdrop -->
		<div
			v-if="menuOpen"
			class="fixed inset-0 z-30"
			@click="emit('update:menuOpen', false)"
		></div>
		<div
			v-if="menuOpen"
			class="absolute end-0 top-full mt-1 z-40 w-60 bg-white border border-ink-200 shadow-fp-lg py-1"
			style="border-radius: 6px"
			@click="emit('update:menuOpen', false)"
		>
			<button
				v-if="baseBoq"
				type="button"
				class="w-full text-start text-xs px-3 py-2 hover:bg-ink-50"
				:class="compareMode ? 'text-brand-700 font-medium' : ''"
				@click="emit('update:compareMode', !compareMode)"
			>
				{{
					compareMode
						? __("✓ Comparing R{0}", [baseBoq.revision])
						: __("Compare to R{0}", [baseBoq.revision])
				}}
			</button>
			<button
				type="button"
				class="w-full text-start text-xs px-3 py-2 hover:bg-ink-50"
				@click="emit('export-csv')"
			>
				⬇ {{ __("Export CSV") }}
			</button>
			<button
				v-if="canCreate('boq') && canCreate('boqItem')"
				type="button"
				class="w-full text-start text-xs px-3 py-2 hover:bg-ink-50"
				@click="emit('revision')"
			>
				+ {{ __("Revision") }}
			</button>
			<button
				v-if="isEditable && canEdit('boq')"
				type="button"
				class="w-full text-start text-xs px-3 py-2 hover:bg-ink-50"
				@click="emit('import-template')"
			>
				{{ __("Import from Template…") }}
			</button>
			<button
				v-if="isEditable && canEdit('boq')"
				type="button"
				class="w-full text-start text-xs px-3 py-2 hover:bg-ink-50"
				@click="router.push(`/boq/${boq.id}/import`)"
			>
				{{ __("Import from Excel…") }}
			</button>
			<button
				v-if="isEditable && canEdit('boq')"
				type="button"
				class="w-full text-start text-xs px-3 py-2 hover:bg-ink-50"
				data-test="boq-refresh-rates"
				@click="emit('refresh-rates')"
			>
				{{ __("Refresh rates from Rate Master…") }}
			</button>
			<button
				v-if="canCreate('boq') && canCreate('boqItem')"
				type="button"
				class="w-full text-start text-xs px-3 py-2 hover:bg-ink-50"
				@click="emit('clone')"
			>
				{{ __("Clone…") }}
			</button>
			<button
				v-if="!hasProject && canEdit('boq')"
				type="button"
				class="w-full text-start text-xs px-3 py-2 hover:bg-ink-50"
				@click="emit('attach')"
			>
				{{ __("Attach to a project…") }}
			</button>
			<button
				v-if="canSetUpWork"
				type="button"
				class="w-full text-start text-xs px-3 py-2 hover:bg-ink-50"
				@click="emit('project', 'setup')"
			>
				{{ __("Set up work packages and tasks…") }}
			</button>
			<template v-if="!isLocked && canDelete('boq')">
				<div class="my-1 border-t border-ink-100"></div>
				<button
					type="button"
					class="w-full text-start text-xs px-3 py-2 hover:bg-ink-50"
					style="color: #b91c1c"
					@click="emit('delete')"
				>
					{{ __("Delete") }}
				</button>
			</template>
		</div>
	</div>
</template>

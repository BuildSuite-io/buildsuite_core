<script setup>
// When a running project books material cost: how it does now, and changing it. Changing it to On
// Purchase Invoice books the billed material still in its store at once, so that is shown first.
// The rules are the server's (utils/expense_booking.py).
import { computed, ref, watch } from "vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import { getProjectExpenseBooking, setProjectExpenseBooking } from "@/data/expenseBookingApi";
import { showToast } from "@/utils/appToast";
import { fmtCurrency } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	open: { type: Boolean, default: false },
	project: { type: Object, default: null },
});
const emit = defineEmits(["close", "changed"]);

const ON_INVOICE = "On Purchase Invoice";
const info = ref(null);
const mode = ref("");
const error = ref("");
const saving = ref(false);

watch(
	() => props.open,
	async (open) => {
		if (!open) return;
		info.value = null;
		error.value = "";
		try {
			info.value = await getProjectExpenseBooking(props.project.id);
			mode.value = info.value.mode;
		} catch (err) {
			error.value = err.message;
		}
	},
	{ immediate: true }
);

const changed = computed(() => !!info.value && mode.value !== info.value.mode);
const toInvoice = computed(() => changed.value && mode.value === ON_INVOICE);
const blocked = computed(() => toInvoice.value && info.value.blocked_by.length > 0);

async function save() {
	saving.value = true;
	error.value = "";
	try {
		await setProjectExpenseBooking(props.project.id, mode.value);
		showToast(__("Material cost booking changed"));
		emit("changed");
		emit("close");
	} catch (err) {
		error.value = err.message;
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="open"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-6"
			@click.self="emit('close')"
		>
			<div
				class="bg-white border border-ink-200 w-full max-w-lg shadow-fp-lg flex flex-col"
				style="border-radius: 12px; max-height: calc(100vh - 3rem)"
				role="dialog"
				:aria-label="__('Book material cost')"
			>
				<header class="px-5 py-3 border-b border-ink-200">
					<h2 class="text-sm font-semibold text-ink-900">
						{{ __("Book material cost") }}
					</h2>
					<p class="text-[11px] text-ink-500 mt-0.5 truncate">{{ project?.name }}</p>
				</header>

				<div class="p-5 overflow-y-auto flex-1 space-y-4">
					<div
						v-if="error"
						class="bg-danger-50 border border-danger-200 rounded-lg px-4 py-3 text-sm text-danger-700"
						role="alert"
					>
						{{ error }}
					</div>
					<template v-if="info">
						<DeskField
							:label="__('When')"
							:hint="
								mode === ON_INVOICE
									? __(
											'When the supplier\'s bill is submitted. No consumption is recorded.'
									  )
									: __('When a material issue records its use.')
							"
						>
							<DeskSelect
								v-model="mode"
								:disabled="!info.can_change"
								data-test="project-expense-booking"
							>
								<option v-for="m in info.modes" :key="m" :value="m">
									{{ __(m) }}
								</option>
							</DeskSelect>
						</DeskField>
						<p v-if="!info.can_change" class="text-xs text-ink-500">
							{{
								__(
									"Only an admin or this project's Project Manager can change it."
								)
							}}
						</p>

						<div
							v-if="blocked"
							class="px-3 py-2 bg-warning-50 border border-warning-100 rounded-md text-xs text-warning-700"
						>
							{{
								__(
									"Billed but not fully received: {0}. Record the receipt first, then change this.",
									[info.blocked_by.join(", ")]
								)
							}}
						</div>
						<template v-else-if="toInvoice">
							<div
								v-if="info.to_book.length"
								class="border border-ink-200 rounded-lg overflow-hidden"
								data-test="to-book"
							>
								<p
									class="px-3 py-2 bg-ink-50 border-b border-ink-200 text-xs text-ink-700"
								>
									{{
										__(
											"Already billed and still in the store. {0} is booked to the project now, without a cost code:",
											[fmtCurrency(info.to_book_value)]
										)
									}}
								</p>
								<div
									v-for="r in info.to_book"
									:key="r.item_code"
									class="flex justify-between px-3 py-2 border-b border-ink-100 last:border-0 text-sm"
								>
									<span class="text-ink-900">{{ r.item_name }}</span>
									<span class="tabular-nums text-ink-600"
										>{{ r.qty }} {{ r.uom }}</span
									>
								</div>
							</div>
							<p class="text-xs text-ink-600">
								{{
									__(
										"Material received but not yet billed stays in stock and is booked by its bill."
									)
								}}
							</p>
						</template>
						<p v-else-if="changed" class="text-xs text-ink-600">
							{{
								__(
									"Cost already booked stays as it is. From now on, record a material issue for what the site uses."
								)
							}}
						</p>
					</template>
				</div>

				<footer
					class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2"
				>
					<button
						type="button"
						class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
						style="border-radius: 6px"
						@click="emit('close')"
					>
						{{ __("Cancel") }}
					</button>
					<button
						type="button"
						class="desk-save-btn"
						:disabled="!changed || blocked || saving"
						data-test="expense-booking-save"
						@click="save"
					>
						{{ saving ? __("Saving…") : __("Change") }}
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>

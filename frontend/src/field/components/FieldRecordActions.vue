<script setup>
// The one action bar every Field record opens with, in view mode (api.field_records): Edit while
// it is a draft the person may change; then the approval workflow's actions when one governs the
// document type (Submit for Approval, Approve, Reject...), otherwise Submit for a draft and Cancel
// once submitted; and Delete for a draft. Each button shows only when the person may do it, so
// the same permissions apply as on the desktop. Cancel and Delete ask first; Reject and Send back
// ask why, and the reason is kept on the record.
//
// Emits: edit, changed (the record's new actions, after an action), deleted, loaded (its actions).
import { computed, ref, watch } from "vue";
import FieldSheet from "./FieldSheet.vue";
import { getRecordActions, runRecordAction } from "@/data/fieldRecordsApi";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

const props = defineProps({
	doctype: { type: String, required: true },
	name: { type: String, required: true },
	// A word for the record in messages: "request", "attendance sheet"...
	noun: { type: String, default: "" },
});
const emit = defineEmits(["edit", "changed", "deleted", "loaded"]);

const actions = ref(null);
const busy = ref("");

async function load() {
	try {
		actions.value = await getRecordActions(props.doctype, props.name);
		emit("loaded", actions.value);
	} catch (err) {
		actions.value = null;
		showToast(err.message, "error");
	}
}
watch(() => [props.doctype, props.name], load, { immediate: true });
defineExpose({ load });

const ASKS_WHY = /reject|send back|return/i;
// What Submit means for a kind, as the full app's Review names it (api.review APPROVE_LABEL):
// finance submitting an expense is verifying it.
const SUBMIT_LABEL = { "Expense Entry": "Verify" };
const DESTRUCTIVE = /reject|cancel|send back|return/i;

// The buttons, the main one first.
const buttons = computed(() => {
	const a = actions.value;
	if (!a) return [];
	const out = [];
	for (const t of a.transitions || []) {
		out.push({
			key: `wf:${t.action}`,
			label: __(t.action),
			action: t.action,
			tone: DESTRUCTIVE.test(t.action) ? "danger" : "primary",
			why: ASKS_WHY.test(t.action),
		});
	}
	if (a.can_submit)
		out.push({
			key: "submit",
			label: __(SUBMIT_LABEL[props.doctype] || "Submit"),
			action: "submit",
			tone: "primary",
		});
	if (a.can_cancel)
		out.push({
			key: "cancel",
			label: __("Cancel"),
			action: "cancel",
			tone: "danger",
			confirm: true,
		});
	if (a.can_delete)
		out.push({
			key: "delete",
			label: __("Delete"),
			action: "delete",
			tone: "danger",
			confirm: true,
		});
	// One main button: the first that moves the record forward; everything else outlined.
	const main = out.findIndex((b) => b.tone === "primary");
	return out.map((b, i) => ({ ...b, main: i === main }));
});
const shown = computed(() => !!actions.value && (actions.value.can_edit || buttons.value.length));

// ---- confirm / reason sheet ------------------------------------------------------------
const asking = ref(null); // the button waiting for a yes or a reason
const reason = ref("");
function press(b) {
	if (b.confirm || b.why) {
		reason.value = "";
		asking.value = b;
		return;
	}
	run(b);
}
const what = computed(() => props.noun || __(props.doctype));
const askTitle = computed(() => {
	const b = asking.value;
	if (!b) return "";
	if (b.action === "delete") return __("Delete this {0}?", [what.value]);
	if (b.action === "cancel") return __("Cancel this {0}?", [what.value]);
	return __("{0}: say why", [b.label]);
});
const askSub = computed(() => {
	const b = asking.value;
	if (!b) return "";
	if (b.action === "delete") return __("{0} is removed for good.", [props.name]);
	if (b.action === "cancel") return __("{0} stays on record as cancelled.", [props.name]);
	return __("The reason is kept on {0} for whoever raised it.", [props.name]);
});

async function run(b) {
	if (busy.value) return;
	if (b.why && !reason.value.trim()) return;
	busy.value = b.key;
	try {
		const res = await runRecordAction(
			props.doctype,
			props.name,
			b.action,
			b.why ? reason.value : ""
		);
		asking.value = null;
		if (res.deleted) {
			showToast(__("{0} deleted", [props.name]));
			emit("deleted");
			return;
		}
		actions.value = res;
		showToast(
			res.state
				? __("{0} is now {1}", [props.name, __(res.state)])
				: b.action === "submit"
				? props.doctype === "Expense Entry"
					? __("{0} verified", [props.name])
					: __("{0} submitted", [props.name])
				: b.action === "cancel"
				? __("{0} cancelled", [props.name])
				: __("{0} updated", [props.name])
		);
		emit("changed", res);
	} catch (err) {
		showToast(err.message, "error");
	} finally {
		busy.value = "";
	}
}

const TONES = {
	primary: "bg-brand-600 text-white active:bg-brand-700",
	danger: "border border-danger-200 bg-white text-danger-700 active:bg-danger-50",
	plain: "border border-ink-200 bg-white text-ink-800 active:bg-ink-50",
};
function toneOf(b) {
	if (b.main) return TONES.primary;
	return b.tone === "danger" ? TONES.danger : TONES.plain;
}
</script>

<template>
	<div v-if="shown" class="fixed bottom-0 inset-x-0 z-40" data-field-record-actions>
		<div class="field-col bg-white border-t border-ink-200 field-action-bar space-y-2">
			<button
				v-for="b in buttons.filter((x) => x.main)"
				:key="b.key"
				type="button"
				class="w-full h-12 rounded-xl text-base font-semibold disabled:opacity-40"
				:class="toneOf(b)"
				:disabled="!!busy"
				:data-field-action="b.action"
				@click="press(b)"
			>
				{{ busy === b.key ? __("Working…") : b.label }}
			</button>
			<div class="flex gap-2">
				<button
					v-if="actions.can_edit"
					type="button"
					class="flex-1 h-11 rounded-xl text-sm font-medium"
					:class="TONES.plain"
					:disabled="!!busy"
					data-field-action="edit"
					@click="emit('edit')"
				>
					{{ __("Edit") }}
				</button>
				<button
					v-for="b in buttons.filter((x) => !x.main)"
					:key="b.key"
					type="button"
					class="flex-1 h-11 rounded-xl text-sm font-medium disabled:opacity-40"
					:class="toneOf(b)"
					:disabled="!!busy"
					:data-field-action="b.action"
					@click="press(b)"
				>
					{{ busy === b.key ? __("Working…") : b.label }}
				</button>
			</div>
		</div>
	</div>

	<FieldSheet v-if="asking" :title="askTitle" :sub="askSub" @close="asking = null">
		<div v-if="asking.why" class="px-4 py-4">
			<label class="block text-sm text-ink-700 mb-1.5" for="field-action-reason">{{
				__("Reason")
			}}</label>
			<textarea
				id="field-action-reason"
				v-model="reason"
				rows="3"
				class="w-full px-3 py-2 text-base border border-ink-200 rounded-xl bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
			/>
		</div>
		<template #footer>
			<button
				type="button"
				class="w-full h-12 rounded-xl text-base font-semibold disabled:opacity-40"
				:class="asking.tone === 'danger' ? 'bg-danger-600 text-white' : TONES.primary"
				:disabled="!!busy || (asking.why && !reason.trim())"
				data-field-action-confirm
				@click="run(asking)"
			>
				{{ busy ? __("Working…") : asking.label }}
			</button>
		</template>
	</FieldSheet>
</template>

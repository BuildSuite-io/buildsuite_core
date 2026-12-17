<script setup>
// Create a project from this estimate (groups → work packages, items → tasks), or set up that work
// on the project it's already attached to. mode: "create" | "setup".
import { ref } from "vue";
import { useRouter } from "vue-router";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import * as boqApi from "@/utils/boqApi";
import { showToast } from "@/utils/appToast";
import { parseFrappeError } from "@/utils/frappeError";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	mode: { type: String, required: true },
	boq: { type: Object, required: true },
	// The bid this estimate was won from, if any (its contract value and payment schedule carry
	// onto the project).
	wonOffer: { type: Object, default: null },
});
// reload: set-up finished on the attached project; the page reloads the BOQ.
const emit = defineEmits(["close", "reload"]);
const router = useRouter();

const form = ref({
	name: props.mode === "create" ? props.boq.title || "" : "",
	code: "",
	category: "",
	startDate: "",
	endDate: "",
	pm: "",
});
const work = ref("tasks"); // 'tasks' | 'packages' | 'none'
const workPlan = ref({ groups: [], total: 0 });
const workGroupIds = ref([]); // selected group names; all selected == build everything
const busy = ref(false);

async function loadWorkPlan() {
	try {
		const plan = await boqApi.boqWorkPlan(props.boq.id);
		workPlan.value = plan;
		workGroupIds.value = plan.groups.map((g) => g.name); // everything selected by default
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Could not load the BOQ groups"), "error");
	}
}
loadWorkPlan();

function toggleWorkGroup(name) {
	const i = workGroupIds.value.indexOf(name);
	if (i === -1) workGroupIds.value.push(name);
	else workGroupIds.value.splice(i, 1);
}
async function confirmProject() {
	if (busy.value) return;
	if (props.mode === "create" && !form.value.name.trim()) {
		showToast(__("Give the project a name."), "error");
		return;
	}
	busy.value = true;
	try {
		// null = build every group (the common case); a subset is only sent when the user unticks some.
		const groupIds =
			workGroupIds.value.length === workPlan.value.groups.length
				? null
				: [...workGroupIds.value];
		if (props.mode === "create") {
			const res = await boqApi.createProjectFromBoq(props.boq.id, {
				name: form.value.name.trim(),
				code: form.value.code.trim() || null,
				projectCategory: form.value.category || null,
				startDate: form.value.startDate || null,
				endDate: form.value.endDate || null,
				pm: form.value.pm || null,
				work: work.value,
				groupIds,
			});
			emit("close");
			showToast(
				__("Project created — {0} work package(s), {1} task(s).", [
					res.work.work_packages,
					res.work.tasks,
				])
			);
			router.push(`/projects/${encodeURIComponent(res.project)}`);
		} else {
			const res = await boqApi.setUpWorkFromBoq(props.boq.id, {
				work: work.value,
				groupIds,
			});
			emit("close");
			showToast(
				__("Set up {0} work package(s) and {1} task(s).", [res.work_packages, res.tasks])
			);
			emit("reload");
		}
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Could not create the project"), "error");
	} finally {
		busy.value = false;
	}
}
</script>

<template>
	<!-- ===== Create-project / set-up-work modal (estimate → Project) ===== -->
	<div
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-6"
		@click.self="emit('close')"
	>
		<div
			class="bg-white border border-ink-200 w-full max-w-2xl shadow-fp-lg flex flex-col"
			style="border-radius: 12px; max-height: calc(100vh - 3rem)"
			@click.stop
		>
			<header
				class="px-5 py-3 border-b border-ink-200 flex items-center justify-between"
				style="border-radius: 12px 12px 0 0"
			>
				<div>
					<h2 class="text-sm font-semibold text-ink-900">
						{{
							mode === "create"
								? __("Create a project from this estimate")
								: __("Set up work packages and tasks")
						}}
					</h2>
					<p class="text-[11px] text-ink-500 mt-0.5">
						{{
							mode === "create"
								? __(
										"Each BOQ group becomes a work package; each item becomes a task."
								  )
								: __(
										"Builds the work breakdown on the attached project. Re-running only adds what's new."
								  )
						}}
					</p>
				</div>
				<button
					type="button"
					class="text-ink-500 hover:text-ink-900 text-lg leading-none flex-shrink-0 ms-3"
					@click="emit('close')"
				>
					×
				</button>
			</header>
			<div class="p-5 overflow-y-auto flex-1 space-y-4">
				<!-- Carried from the won bid -->
				<div
					v-if="mode === 'create' && wonOffer"
					class="bg-brand-50 border border-brand-200 px-3 py-2 text-xs text-brand-800"
					style="border-radius: 6px"
				>
					{{
						__(
							"Won from {0} {1} — its contract value and payment schedule carry onto the project.",
							[wonOffer.kind, wonOffer.name]
						)
					}}
				</div>

				<!-- Project details (create only) -->
				<div v-if="mode === 'create'" class="grid grid-cols-2 gap-3">
					<DeskField :label="__('Project name')" required>
						<DeskInput v-model="form.name" :placeholder="__('Project name')" />
					</DeskField>
					<DeskField :label="__('Project ID')">
						<DeskInput v-model="form.code" :placeholder="__('Auto')" />
					</DeskField>
					<DeskField :label="__('Category')">
						<DeskLinkPicker
							v-model="form.category"
							doctype="Project Category"
							label-field="name"
							value-field="name"
							:placeholder="__('Optional')"
						/>
					</DeskField>
					<DeskField :label="__('Project manager')">
						<DeskLinkPicker
							v-model="form.pm"
							doctype="User"
							label-field="full_name"
							value-field="name"
							:search-fields="['full_name', 'name']"
							:placeholder="__('Optional')"
						/>
					</DeskField>
					<DeskField :label="__('Start date')">
						<DeskInput v-model="form.startDate" type="date" />
					</DeskField>
					<DeskField :label="__('End date')">
						<DeskInput v-model="form.endDate" type="date" />
					</DeskField>
				</div>

				<!-- What to build -->
				<DeskField :label="__('Set up the work')">
					<div class="space-y-1.5">
						<label class="flex items-start gap-2 text-xs cursor-pointer">
							<input type="radio" value="tasks" v-model="work" class="mt-0.5" />
							<span>
								<span class="font-medium text-ink-900">{{
									__("Work packages + tasks")
								}}</span>
								<span class="text-ink-500">
									—
									{{ __("a work package per group, a task per item") }}</span
								>
							</span>
						</label>
						<label class="flex items-start gap-2 text-xs cursor-pointer">
							<input type="radio" value="packages" v-model="work" class="mt-0.5" />
							<span>
								<span class="font-medium text-ink-900">{{
									__("Work packages only")
								}}</span>
								<span class="text-ink-500"> — {{ __("no tasks") }}</span>
							</span>
						</label>
						<label
							v-if="mode === 'create'"
							class="flex items-start gap-2 text-xs cursor-pointer"
						>
							<input type="radio" value="none" v-model="work" class="mt-0.5" />
							<span>
								<span class="font-medium text-ink-900">{{
									__("Nothing yet")
								}}</span>
								<span class="text-ink-500">
									—
									{{ __("just the project; set up the work later") }}</span
								>
							</span>
						</label>
					</div>
				</DeskField>

				<!-- Groups to include -->
				<DeskField
					v-if="work !== 'none'"
					:label="__('Groups ({0} selected)', [workGroupIds.length])"
				>
					<div
						class="border border-ink-200 divide-y divide-ink-100 max-h-56 overflow-y-auto"
						style="border-radius: 6px"
					>
						<label
							v-for="g in workPlan.groups"
							:key="g.name"
							class="flex items-center gap-2 px-3 py-1.5 text-xs cursor-pointer hover:bg-ink-50"
						>
							<input
								type="checkbox"
								:checked="workGroupIds.includes(g.name)"
								@change="toggleWorkGroup(g.name)"
							/>
							<span class="font-mono text-ink-500">{{ g.code }}</span>
							<span class="text-ink-900 truncate flex-1">{{ g.group_name }}</span>
							<span
								v-if="g.has_work_package"
								class="text-[10px] px-1 py-0.5 bg-ink-100 text-ink-500"
								style="border-radius: 2px"
								>{{ __("WP exists") }}</span
							>
							<span class="text-ink-500">{{
								work === "tasks"
									? __("{0} task(s)", [g.new_tasks])
									: __("{0} item(s)", [g.item_count])
							}}</span>
							<span class="text-ink-700 tabular-nums">{{ fmtINR(g.amount) }}</span>
						</label>
						<div
							v-if="!workPlan.groups.length"
							class="px-3 py-3 text-xs text-ink-500 text-center"
						>
							{{ __("This BOQ has no groups.") }}
						</div>
					</div>
				</DeskField>
			</div>
			<footer
				class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2"
				style="border-radius: 0 0 12px 12px"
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
					:disabled="busy || (mode === 'create' && !form.name.trim())"
					@click="confirmProject"
				>
					{{
						busy
							? __("Working…")
							: mode === "create"
							? __("Create project")
							: __("Set up work")
					}}
				</button>
			</footer>
		</div>
	</div>
</template>

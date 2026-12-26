<script setup>
// A claim to the client, printed with the Print Format set as the doctype's default in Desk
// (ServerPrintDocument). Cost and margin are never on it.
import ServerPrintDocument from "@/components/ServerPrintDocument.vue";
import { __ } from "@/utils/translate";

const props = defineProps({ id: { type: String, required: true } });
</script>

<template>
	<ServerPrintDocument
		doctype="Client Bill"
		:name="props.id"
		:back-to="`/client-bills/${props.id}`"
		:back-label="__('Back to the claim')"
	/>
</template>

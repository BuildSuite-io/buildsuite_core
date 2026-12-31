<script setup>
// Sales › Customers: the Customers panel, which renders its own page, under the Sales trail.
import FinanceCustomersPanel from "@/views/finance/FinanceCustomersPanel.vue";
import { __ } from "@/utils/translate";

const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Sales"), to: "/sales" },
	{ label: __("Customers") },
];
</script>

<template>
	<FinanceCustomersPanel :breadcrumbs="breadcrumbs" />
</template>

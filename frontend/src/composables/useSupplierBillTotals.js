// The supplier bill's TDS and Net payable waterfall, from ERPNext's own totals.
// TDS as ERPNext computed it (api.supplier_bill._tds_summary), and the prototype's waterfall:
// Net total → discount → taxable → + taxes → invoice value → − TDS.
import { computed } from "vue";

export function useSupplierBillTotals(bill) {
	const tds = computed(
		() => bill.value?.tds || { apply_tds: false, category: null, rate: 0, amount: 0, note: "" }
	);
	const waterfall = computed(() => {
		const b = bill.value || {};
		const gross = Number(b.total) || Number(b.net_total) || 0;
		const taxable = Number(b.net_total) || 0;
		const taxes = (b.taxes || []).reduce((a, t) => a + (Number(t.tax_amount) || 0), 0);
		const onGrand = b.additional_discount_on === "Grand Total";
		const discount = Number(b.discount_amount) || 0;
		const netDiscount = onGrand ? 0 : Math.max(0, gross - taxable);
		const grandTotal = taxable + taxes;
		const grandDiscount = onGrand ? discount : 0;
		const invoiceValue = grandTotal - grandDiscount;
		const tdsAmount = Number(tds.value.amount) || 0;
		return {
			gross,
			netDiscount,
			taxable,
			taxes,
			grandTotal,
			grandDiscount,
			invoiceValue,
			discount: netDiscount || grandDiscount || Number(b.additional_discount_percentage) > 0,
			netPayable: Math.max(0, invoiceValue - tdsAmount),
		};
	});
	return { tds, waterfall };
}

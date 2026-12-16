# Arabic translation (machine draft)

`buildsuite_core/translations/ar.csv` holds the Arabic strings for BuildSuite Core: the SPA (`/core`) and the server messages. The Field app (`/field`) is part of BuildSuite Pro, which carries its own rows (`buildsuite_pro/translations/ar.csv`).

> **Status: machine draft. It needs review by a native Arabic speaker before customers see it.**
> It was translated from the English source strings in one pass and checked by a script, not by a person.
> Treat every row as a proposal.

## Language choices

- **Variety:** Modern Standard Arabic in a professional construction and business register, for customers in the GCC (UAE, KSA).
- **Gender:** neutral wording where possible: verbal nouns ("حفظ", "اعتماد") on buttons, and the plural or passive voice in messages.
- **Digits:** Latin digits (0-9) everywhere. The SPA formats numbers with `ar-u-nu-latn`, so the CSV never contains Arabic-Indic digits (٠-٩).
- **Punctuation:** the Arabic comma "،" and question mark "؟" inside Arabic sentences. "." and ":" stay as they are. "…", "·" and "—" are kept from the English.
- **Not translated:** brand and product names (BuildSuite, BuildSuite Field, ERPNext, Frappe, Resend, WhatsApp), Indian tax codes (GST, TDS, HSN, SAC, GSTIN, PAN), currency codes, document ids, field codes, file formats (CSV, PDF, XLSX) and URLs. "Gantt" stays as a term.
- **Other abbreviations are spelled out:** "BOQ" becomes "جدول الكميات", "PO" becomes "أمر الشراء", "MR" becomes "طلب المواد", "WO" becomes "أمر العمل", "SCO" (Scope Change Order) becomes "أمر تغيير النطاق", "MB" becomes "سجل القياسات". Arabic users rarely use the English abbreviations.

## Glossary

One Arabic term per concept, used everywhere. Where Frappe or ERPNext's own Arabic catalogues (`frappe/locale/ar.po`, `erpnext/locale/ar.po`) have a good term, BuildSuite uses the same one, so the SPA reads like the Desk. Where theirs is wrong or clashes with another term, the table says so.

### Projects and estimation

| English | Arabic | Notes |
| --- | --- | --- |
| Project | مشروع (المشاريع) | Same as Frappe. |
| Task | مهمة (المهام) | Same as Frappe. Only for project tasks. |
| To-do | مهمة مكتبية (المهام المكتبية) | Office jobs (Frappe ToDo). Kept apart from project Tasks. Frappe uses "قائمة المهام" for the ToDo list. |
| Work Package | حزمة عمل (حزم العمل) | |
| Stage | مرحلة (المراحل) | |
| Milestone | معلم رئيسي | |
| Bill of Quantities, BOQ | جدول الكميات | |
| BOQ item / line | بند (البنود) | A stock **Item** is "صنف". |
| Item (stock) | صنف (الأصناف) | Same as ERPNext. |
| Assembly | بند مركّب (البنود المركّبة) | |
| Rate | سعر الوحدة / السعر | ERPNext's "سعر السلعة المفردة" is too long. |
| Rate Master | دليل الأسعار | |
| Estimate / Estimation | تقدير (التقديرات) / التقدير | |
| Tender | مناقصة | |
| Quotation | عرض سعر (عروض الأسعار) | ERPNext: "عرض أسعار". |
| Lead | عميل محتمل | ERPNext's "مبادرة البيع" reads oddly. |
| Customer / Client | العميل | Same as ERPNext. |
| Supplier | المورّد | Same as ERPNext. |
| Subcontractor | مقاول الباطن (مقاولو الباطن) | |
| Subcontract (module) | التعاقد من الباطن | Same as ERPNext "Subcontracting". |
| Scope | النطاق | |
| Scope Change Order (SCO) | أمر تغيير النطاق | |
| Variation | تغيير | |
| Bid / Award | عطاء / الترسية | |
| Earnest money (EMD) / Performance guarantee | تأمين العطاء / ضمان حسن التنفيذ | |
| Preliminaries | الأعمال التمهيدية | |
| Dependency / Predecessor / Successor | الارتباط / المهمة السابقة / المهمة اللاحقة | |
| Lag / Lead (scheduling) | الفاصل الزمني / تقدّم | |
| Revision | تنقيح | Kept apart from Review ("مراجعة"). |
| Schedule | الجدول الزمني | |
| Progress | الإنجاز | "Progress Entry" is "قيد إنجاز". |
| Site | الموقع | The construction site. |
| Template | قالب | Same as ERPNext. |

### Site execution, procurement and stock

| English | Arabic | Notes |
| --- | --- | --- |
| Work Order | أمر عمل (أوامر العمل) | Same as ERPNext. |
| Measurement Book | سجل القياسات | |
| Material Request | طلب مواد (طلبات المواد) | Same as ERPNext. |
| Purchase Order | أمر شراء (أوامر الشراء) | Same as ERPNext. |
| Purchase Receipt | إيصال استلام مشتريات | "Receipt" alone is "استلام". |
| Delivery | التسليم | Same as ERPNext. |
| Stock | المخزون | ERPNext uses "المخازن" for the module. |
| Material Issue | صرف مواد | Same as ERPNext. |
| Consumption | الاستهلاك | ERPNext's "اهلاك" means depreciation, so it is not used. |
| Warehouse | المستودع | Same as Frappe. |
| Store | المخزن | |
| Equipment / Machinery | المعدات / الآليات | |
| Procurement / Buying | المشتريات | |

### Finance

| English | Arabic | Notes |
| --- | --- | --- |
| Petty Cash | النثرية | "Petty cash fund" is "صندوق النثرية". |
| Float / holder (petty cash) | العهدة / صاحب العهدة | |
| Disburse | صرف | |
| Expense | مصروف (المصروفات) | |
| Invoice | فاتورة | Same as ERPNext. |
| Bill (supplier) | فاتورة مورّد | |
| Subcontractor / running bill | مستخلص (المستخلصات) | The usual GCC term for a contractor's progress bill. "RA bill" is "مستخلص جارٍ". "Client Bill" is "مستخلص العميل". |
| Certified (bill amount) | مصادَق عليه | Kept apart from Approved ("معتمد"). |
| Payment | دفعة (المدفوعات) | |
| Advance | دفعة مقدّمة (الدفعات المقدّمة) | An employee advance is "سلفة". |
| Retention | المحتجزات / مبلغ الاحتجاز | |
| Cost Code | رمز التكلفة | |
| Cost Center | مركز التكلفة | Same as ERPNext. |
| Journal Entry | قيد يومية | |
| Project Finance (module) | مالية المشاريع | |
| AR / AP aging | أعمار الذمم المدينة / الدائنة | |
| Outstanding | المستحق | |
| Payable / Receivable | مستحق الدفع / مستحق القبض | |
| Company | الشركة | |
| Account | الحساب | |

### Workflow and document states

| English | Arabic | Notes |
| --- | --- | --- |
| Workflow | سير العمل | Same as Frappe. |
| Approve / Approved | اعتماد / معتمد | |
| Reject / Rejected | رفض / مرفوض | Same as Frappe. |
| Send back | إرجاع للتعديل | |
| Submit / Submitted | تسجيل / مسجّل | Same as Frappe's Desk button. "Submit for approval" is "إرسال للاعتماد". |
| Draft | مسودة | Frappe's catalogue has "مشروع", which clashes with Project. |
| Cancel / Cancelled | إلغاء / ملغى | |
| Amend | تعديل | Same as Frappe. |
| Edit | تحرير | Kept apart from Amend. |
| On hold | معلّق | |
| Review | مراجعة | |

### People and the field

| English | Arabic | Notes |
| --- | --- | --- |
| Persona | الملف الوظيفي | A BuildSuite bundle of roles. |
| Role | الدور | |
| Site Engineer | مهندس الموقع | |
| Foreman | رئيس العمال | |
| Project Manager | مدير المشروع | Same as ERPNext. |
| Quantity Surveyor | مهندس الكميات | |
| Procurement Officer | مسؤول المشتريات | |
| Store Keeper | أمين المخزن | |
| Accountant | المحاسب | |
| Director | المدير العام | |
| Attendance | الحضور | |
| Crew | طاقم (الطواقم) | "Team" is "فريق". |
| Headcount | عدد الأفراد | |
| Labour / Worker | العمالة / عامل | |
| Overtime | العمل الإضافي | |
| Field app | تطبيق الموقع | The product name "BuildSuite Field" is not translated. |
| Raise (a request) / File (an entry) | إصدار / تسجيل | |
| Workspace | مساحة العمل | |
| Dashboard | لوحة المعلومات | |

### Recurring phrases

| English | Arabic |
| --- | --- |
| Loading… / Saving… | جارٍ التحميل… / جارٍ الحفظ… |
| Failed to load X / Could not load X | تعذّر تحميل X |
| Failed to save / delete / create / update | تعذّر الحفظ / الحذف / الإنشاء / التحديث |
| Nothing here yet. | لا يوجد شيء هنا بعد. |
| No X yet | لا توجد X بعد |
| Search X… | البحث في X… |
| Optional. | اختياري. |
| e.g. … | مثال: … |
| {0}d ago / {0}h ago / {0}m ago | منذ {0} يوم / منذ {0} ساعة / منذ {0} دقيقة |

### Arrows and quoted values

- Arrows that point to "next" or "go to" ("See all →", "Next →") are mirrored ("←") so that they point forward in a right-to-left line. "← Prev" becomes "→ السابق". A data arrow between two values ("{0} → {1}") is not mirrored.
- Values that are stored or typed as-is stay in English inside the quotes: role names (System Manager), Select options ('Project ID', 'Manual', "Subcontractor") and Desk field labels quoted in messages. Translating them would point users to a value that does not exist.

## Numbers in sentences

Arabic nouns change form with the number: one, two, 3-10 and 11 or more each take a different form. The placeholder can be any number, so the draft does one of two things:

- it puts the count after a label: "العناصر: {0}";
- it puts the number before a singular noun, the compact form most Arabic software uses: "{0} عنصر".

Both read correctly for most numbers but not for all. Where English has separate singular and plural strings, both get the neutral form.

## How to review

1. Open `buildsuite_core/translations/ar.csv`. Column 1 is the English source and must not change: it is the lookup key. Column 2 is the Arabic.
2. Edit only column 2. Keep every placeholder exactly as in the source: `{0}`, `{1}`, `%s`, HTML tags, `&nbsp;`, a literal `\n`, leading or trailing spaces, and "…".
3. Keep the file valid CSV: quote a field that contains a comma, a quote or a line break, and double any quote inside it (`""`). A spreadsheet that saves CSV in UTF-8 does this for you.
4. If you change a glossary term, change it in every row and in this file.
5. Reload: `bench --site <site> clear-cache`, then set the user's language to Arabic. The SPA switches to right-to-left on its own.

## Known weak spots

- **Plurals and gender with numbers**, see above. Strings such as "{0} items" or "{0} days overdue" need a native eye.
- **Construction jargon:** retention, certified amount, running bill or "مستخلص", measurement book, rate master, assembly, work package, scope and progress entry. Terms differ between the UAE, KSA and Egypt-trained staff.
- **Short labels without context:** single words such as "Open", "Issue", "Hold", "Due", "Raised", "Book" and "Register" can be a verb or a noun. The draft guesses from the strings around them.
- **Desk terms:** a few terms differ from Frappe and ERPNext's Arabic on purpose (Draft, Edit, Consumption, Lead). If the Desk catalogue is fixed upstream, align again.
- **Indian-market strings** (GST, TDS, HSN) are translated, but GCC customers will rarely see them.
- **Sentence fragments split by inline tags.** Some sentences are split into separate strings around a link, a button name or a bold value, and the pieces are joined in English word order. Arabic word order often differs, so each piece was translated on its own and the joined sentence may read awkwardly. Check these on screen:
  - Unit mismatch on a BOQ line: "Unit mismatch — this item is" … "but the rate is per" … ". The rate check compares…".
  - Assembly picker: "Pick it out of the library — … use" … "on the grid.".
  - Cancelled or posted records: "This record is" … "cancelled" … "— the quantities went back to site stock. Click" … "to create a corrected Draft."; "This request is" … "— it's out of the procurement queue. Click" … "to raise a corrected draft."; "to make changes", ", and make a revision to change it.", "not found.".
  - Progress entry: "Selected task" … "is currently at" … ". The Cumulative progress % you enter below…"; "⚠ Older entry — task's current progress is".
  - Stage review: "No delay reasons logged. Use" … "to record one."; "{0} task(s) linked · manage via the" … "button on the page."; "progress entry/entries filed against this stage's tasks…"; "day total" / "days total"; "done ·".
  - Invoices and advances: "Apply on" … "(before tax) or" … "(after tax)."; ". Outstanding"; "Unlinked advances paid to" … ". Current outstanding" … "— the suggested allocation settles…"; "Unadjusted advances received from"; "— adjust it/them against this invoice…"; "Latest:".
  - Company letter head: "Logo and subtext for" … ", shown in the" … "that fronts every print…".
  - Workspace tile settings: "Tiles render in the {0} workspace… Set a" … "(its Desk route is used)" … "or" … "(an in-app path like" … ", or a Desk URL like" … "). Route overrides Report."; "DocType tiles render in the {0} workspace's" … "Records" … "group. Each opens…".
  - Developer and prototype pages: "All domain data lives in your browser's" … "— no backend, no API…" … "this browser only"; "Attachment file bytes live as" … "URLs in the renderer process…"; "Wipe" … "and re-hydrate from seed…"; "You're viewing this form as" … ". Saving requires the System Manager role.".
  - Other: "No printable document for", "brings it into this report.", "Linking the item to a Rate Master entry under", "{0} — read-only · use", "Logged in as", "{0} · {1} · This will be", "No template configured for", "template. Your existing tasks…", "Log site spend. It hits balances & reports once", "Advances to site holders. Spend is logged separately under", "days past" / "days to", "over" / "under", "and it follows".
  The lasting fix is in the code, not the CSV: pass the inline part as a placeholder (`__("Click {0} to create a corrected Draft.", [link])`), so that each language can put it where its grammar needs it.
- **Flow arrows** in "Ordered → received → consumed → at site" are mirrored ("←") so that they follow the right-to-left reading order.

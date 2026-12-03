# Payments Received Layout QA Report

## Scope and implementation

The original form correction remains in place: New/Edit use the reference's
horizontal label-and-control rows, invoice/advance tabs, invoice allocation
table, payment summary, sticky actions, and customer-details drawer rather than
the former three-card layout.

The expanded work adds:

- A Payments Received listing table with date, payment number, reference,
  customer, invoice, mode, amount, and unused amount columns; search, filters,
  sorting, selection, pagination, and loading/error/empty states.
- A split payment-receipt view with payment navigation and actions for Edit,
  Send, PDF/Print, Refund, journal, Void/Delete, attachments, and history.
- Payment list API date/status filters, sorting, and customer contact details.
- Payment allocation and received/applied/refunded/excess/unused totals in both
  existing PDF template render layouts.
- A same-origin frame policy for the Payments Received PDF response so the
  receipt can be embedded without changing other modules' frame policy.

Existing APIs, accounting services, payment validation, and PDF templates remain
the source of business data and accounting behavior. Invoice allocation remains
limited to eligible SENT/partially-paid invoices.

## Verification

Passed:

- `python manage.py test books.test_pdf_templates` — 20 tests passed, including
  receipt allocation/summary rendering, list filters/customer details, selected
  template rendering, and the Payments Received same-origin response header.
- After correcting customer billing city/pincode mapping, the two affected
  detail/template tests passed again.
- `python manage.py test books.test_invoice_payment_integration` — 7 tests
  passed in the form implementation pass, including customer advances,
  allocations, TDS, and journal behavior.
- `python manage.py check`
- `python manage.py makemigrations --check --dry-run`
- `node --check books\static\books\js\pages.js`
- `node --check books\static\books\js\forms.js`
- `git diff --check`

For isolated browser QA, a separate SQLite database and test account were used;
the regular project database was not changed. The seeded payment appeared in
the real list API, its detail opened in the split view, and the PDF endpoint
returned `application/pdf` with `X-Frame-Options: SAMEORIGIN`. The generated
one-page PDF text was extracted and verified to include the actual payment,
customer, invoice allocation, and all five payment summary totals.

## Visual QA and limitations

The reference images in `s1.zip` were inspected, including the specified
Payments Received list, split receipt preview, PDF, and allocation table
screens. The authenticated app screenshot confirms the list and split-view
structure render with the seeded payment.

The automated browser screenshot showed a blank PDF plugin area inside the
receipt iframe, even though the same-origin response and the PDF's extracted
content were valid. Therefore the in-frame PDF visual rendering, side-by-side
receipt-template comparison, and print appearance are **not visually accepted**
in this browser environment. The full interactive matrix (all toolbar actions,
filters, pagination, responsive overflow, and other-module regression) was
also not completed. No claim is made that these visual and interaction checks
passed.

## Changed files

Expanded listing/preview/PDF work:

- `books/static/books/js/pages.js`
- `books/api.py`
- `books/pdf_templates.py`
- `books/test_pdf_templates.py`

The previously pushed form correction also changed:

- `books/static/books/js/forms.js`
- `books/models.py`
- `books/migrations/0084_paymentreceived_description_of_supply.py`
- `books/test_invoice_payment_integration.py`
- `PAYMENTS_RECEIVED_LAYOUT_QA_REPORT.md`

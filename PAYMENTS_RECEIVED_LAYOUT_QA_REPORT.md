# Payments Received Layout QA Report

## Scope

Updated the Payments Received New/Edit form to use the reference's horizontal
label-and-control layout instead of the prior three-card arrangement. Existing
payment APIs and accounting services remain responsible for payment validation,
allocations, and journal posting.

## Implementation

- Added Invoice Payment and Customer Advance tabs, the customer/PAN section,
  advance-specific fields, and a customer details drawer.
- Reworked invoice allocation, date filtering, payment summary, and sticky form
  actions within the Payments Received form.
- Kept customer advance description-of-supply data through create, edit, detail,
  and receipt PDF rendering.
- Preserved per-customer form state when updating PAN and mapped branch selection
  to the existing business-location API field.
- Only SENT and partially paid invoices are shown for allocation; drafts are
  excluded.

## Verification

Passed:

- `node --check books\static\books\js\forms.js`
- `python manage.py makemigrations --check --dry-run`
- `python manage.py check`
- `python manage.py test books.test_invoice_payment_integration` — 7 tests passed,
  including draft/paid customer advances, advance edits, invoice allocations,
  TDS, and journal behavior.
- `git diff --check`

The integration test also verifies that description-of-supply data persists
through payment detail retrieval and a partial update.

## Visual QA

Reviewed the reference images `171136`, `171157`, `171225`, `171356`, and `171426`
from `s1.zip` for tab placement, horizontal field alignment, invoice allocation,
advance-field order, sticky actions, and the customer drawer. The Payments
Received form markup was changed directly; the form fields use two-column
label/control rows rather than the previous three-card layout.

An authenticated screenshot of the modified application could not be captured:
the local app opened to its sign-in page and no test credentials were available.
Therefore side-by-side visual acceptance, live scrolling/overflow checks, and
browser-console checks remain unverified. The reference review is not a
substitute for that required live visual test.

## Regression status

The focused invoice/payment integration tests and Django checks pass. No broader
regression suite or authenticated browser workflow was run in this pass.
The earlier document-numbering test run recorded two HTTP 400 failures; that
suite was not rerun as part of this layout correction.

## Changed files

- `PAYMENTS_RECEIVED_LAYOUT_QA_REPORT.md`
- `books/static/books/js/forms.js`
- `books/models.py`
- `books/api.py`
- `books/pdf_templates.py`
- `books/migrations/0084_paymentreceived_description_of_supply.py`
- `books/test_invoice_payment_integration.py`

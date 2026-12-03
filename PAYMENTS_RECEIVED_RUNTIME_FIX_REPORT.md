# Payments Received Runtime Fix QA Report

Date: 2026-12-03

## Changes

- Removed automatic Deposit To selection and the backend fallback to the first bank account. Missing, invalid, inactive, or out-of-organization accounts are rejected.
- Kept new bank-account creation inside the Payments Received flow, updated the current form's options from the create response, and preserved the user's existing selection and entered payment data.
- Built payment-form account labels from the account name, bank name, and masked last four digits; balances are no longer shown, and the Add New action has only one plus icon.
- Replaced the TDS buttons with keyboard-accessible native radio controls synchronized with the existing API checkbox state.
- Made the Payments Received customer drawer opaque and raised its stacking order.
- Widened the Payments Received Rows selector to avoid clipping.
- Fixed the allocation map's scope so the payment submit handler can read the allocations selected in the form.

## Validation

- `manage.py test books.test_invoice_payment_integration`: **8 tests passed**.
- `node --check books/static/books/js/forms.js`: passed.
- `node --check books/static/books/js/pages.js`: passed.
- Pylance syntax checks for `books/api.py` and `books/test_invoice_payment_integration.py`: no syntax errors.
- `git diff --check`: passed.
- Browser QA used an isolated SQLite database and test organization:
  - New payment opened with Deposit To blank; account labels omitted balances and showed bank/masked account details.
  - TDS No/Yes radios were visible and toggled the existing submission state.
  - Customer drawer background computed to opaque white; closing it preserved the entered amount.
  - Rows selector computed width was 92px.
  - Creating a bank account made one POST, kept the payment form/customer/amount open, retained the blank Deposit To selection, and added the new account to its options.
  - Saving a draft made one payment POST and produced one list row. Editing it loaded its original account and payment details.
  - No browser console or page errors occurred after the allocation-scope fix.
- The isolated QA server and database were stopped and removed.

## Additional test result

A combined run of the payment integration tests and `books.test_item_table_quick_create` completed 16 tests: all 8 payment integration tests passed; 8 item-form source-assertion tests failed on item-form handlers/icons/optional-control patterns outside this change's scope.

## Visual comparison

Interactive browser checks were completed for the defects above. A side-by-side comparison against the supplied screenshot ZIP was not performed in this runtime-fix pass.
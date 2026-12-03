# Payments Received QA Report

## Test Summary

| Test ID | Module/Function | Expected Result | Actual Result | Status | Evidence |
|---|---|---|---|---|---|
| PR-QA-001 | Django migration graph | Migration graph has no conflicting leaves | Merged the 0079 migration heads and generated final model migrations | Pass | `python manage.py makemigrations --check --dry-run` reported no changes |
| PR-QA-002 | Payment received integration | Create, edit, apply, TDS, email, delete, and cross-organization flows work | 7 targeted integration tests passed | Pass | `python manage.py test books.test_invoice_payment_integration` |
| PR-QA-003 | Frontend build | Existing React application builds successfully | Vite production build completed successfully | Pass | `npm run build` in `frontend/` |
| PR-QA-004 | Organization isolation | A payment from another organization is inaccessible | Covered by the integration suite | Pass | `test_payment_detail_is_organization_scoped` |
| PR-QA-005 | Paid receipt editing | Editing a paid receipt reverses old accounting effects and reposts once | Implementation added; no dedicated browser verification performed | Implemented / Not browser-verified | Backend edit update logic |
| PR-QA-006 | Refund | Refund validates balance, posts reversal, adjusts invoices and bank state | Implementation added; no dedicated browser verification performed | Implemented / Not browser-verified | `/api/payments-received/<id>/refund/` |
| PR-QA-007 | PDF templates | Template/editor regression suite passes | Included in the 24 passing PDF-template and payment integration tests | Pass | `python manage.py test books.test_pdf_templates books.test_invoice_payment_integration --verbosity 1` |
| PR-QA-008 | Statement email attachments | Customer statement email includes PDF and CSV attachments | Updated assertion verifies both attachment MIME types | Pass | `python manage.py test books.test_phase3_reports --verbosity 1` |
| PR-QA-009 | Migration lock and reports | Related migration-lock and phase 3 report tests pass | 5 tests passed after updating the attachment assertion | Pass | `python manage.py test books.test_migration_lock books.test_phase3_reports --verbosity 1` |
| PR-QA-010 | Payment landing route | The route must render the implemented Payments Received page instead of an undefined handler | Implemented an explicit `paymentsReceivedPage` route/page handler | Pass | `node --check` and source-level route validation |
| PR-QA-010A | Payment landing empty state | Empty state must show the required title, actions, and lifecycle | Empty state implemented with exact text and payment method/lifecycle sections | Implemented / Not browser-verified | `books/static/books/js/pages.js` |
| PR-QA-011 | Payment listing arrangement | List must use the required Payment #, Reference Number, Customer, Invoice, Amount, and Unused Amount columns | Listing configuration updated to the required columns | Pass | `books/static/books/js/pages.js` |
| PR-QA-012 | JavaScript syntax | Payments Received scripts must parse successfully | Both `pages.js` and `app.js` passed `node --check` | Pass | JavaScript syntax check |
| PR-QA-013 | Payment integration | Payment create/edit/status/invoice synchronization flows must pass | 10 targeted integration and invoice-sync tests passed | Pass | `python manage.py test books.test_invoice_payment_integration books.test_invoice_status_sync --verbosity 1` |
| PR-QA-014 | Django migration state | Model changes must not leave pending migrations | No model migration changes detected | Pass | `python manage.py makemigrations --check --dry-run` |
| PR-QA-015 | Document numbering | Payment and vendor document numbering suites must pass | Vendor numbering and a Payment Received numbering case returned 400 in the existing suite; investigation remains open | Fail | `python manage.py test books.test_document_numbering` |

## Files Changed

The complete authorized staged worktree contains 122 changed paths: payment APIs/models/migrations; PDF template rendering, editor UI, tests, and mirrored frontend/static assets; deployment and migration scripts/docs; README/build configuration; and deletion of the `reference_screenshots` archive. The full path-level inventory is available in `git diff --cached --name-status`.

This final UI correction changed:
- `books/static/books/js/pages.js` — added the Payments Received landing-page handler, required empty state/lifecycle UI, corrected page title, and updated listing and customer-navigation columns.
- `PAYMENTS_RECEIVED_QA_REPORT.md` — added final syntax, route, integration, migration, and numbering evidence.

## APIs Modified

- `PUT /api/payments-received/<id>/` — paid/draft receipt editing now reverses stale accounting before reposting.
- `POST /api/payments-received/<id>/refund/` — validates refundable balance, reverses allocations, updates bank and journal state, and records audit history.

## Accounting and Security Changes

- Payment bank/cash deposit selection no longer silently creates a fallback `Bank Account`.
- Paid receipt edits remove old invoice allocations, bank transactions, and original journals before reposting.
- Refund submissions are tenant-scoped and restore invoice balances through allocation reversal.
- Refund status and cumulative refunded amount are persisted.

## Bugs Fixed

- Paid receipts can be updated instead of being rejected.
- Payment refunds can no longer be requested through a nonexistent frontend-only path.
- Migration leaves that blocked Django test/startup were merged.
- The landing page label now uses `All Received Payments`.
- Payment listings expose the required reference, customer, invoice, amount, and unused amount columns.

## Remaining Issues

- Browser automation was not available for visual screenshot-by-screenshot verification.
- Send SMS, PDF template preview, attachment popup, and split payment-detail interactions rely on existing application workflows and need dedicated browser QA.
- `Status` and refund behavior should receive dedicated automated tests for partial/full refund, repeated refund, and bank-charge/TDS reversals.
- Refund and paid-edit accounting should receive additional exact journal-balance assertions.
- The deployment-script unittest invocation discovered zero tests; deployment script changes have not been independently validated.

## Performance and Security Observations

- No dedicated load test was run.
- Payment detail, journal, attachment, and edit operations remain organization-scoped by existing resource authorization.
- Refund and edit operations use atomic database transactions and tenant-scoped lookups.

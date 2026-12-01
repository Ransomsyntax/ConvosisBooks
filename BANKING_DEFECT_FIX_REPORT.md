# Banking and Manual Journals Defect Fix Report

## Summary

The Banking import and Manual Journal issues were reproduced and traced to mismatches between the UI and API data flow. Targeted fixes were made without changing transaction calculations or unrelated Sales/Purchase workflows. No production deployment was performed.

## Confirmed root causes

- The Banking UI advertised multiple statement formats, but the import path parsed CSV only. The API also silently selected the first bank account when no account was supplied and did not scope that selection to the user's organization.
- The transaction account filter expected a `bank_account` response field, while the API returned `bank_account_id`.
- Statement batches retained only the filename; the uploaded original was not persisted and the Download action had no working endpoint.
- Manual Journal Notes are rendered as a `<textarea>`, but the save handler queried for an `<input>`, causing a runtime error.
- Draft journal lines were stored in `draft_data`, while detail responses and totals read only persisted journal items. Reopening a draft therefore lost its lines and totals.
- Attachment handling validated too late and did not check failed HTTP responses. Newly created journals with attachments also needed to be saved as drafts until upload completed, then published.

## Files changed

- `books/api.py` — validate CSV uploads and headers, require an organization-owned account, persist original statements transactionally, add an organization-scoped statement download endpoint, and serialize/update/publish Manual Journal draft lines correctly.
- `books/models.py` and `books/migrations/0079_bank_statement_original_upload.py` — add an optional original statement file field after the target branch's existing `0078` migration.
- `books/urls.py` — register the statement download route.
- `books/test_import_flow.py` — cover explicit account selection, tenant isolation, CSV validation, persistence/download, and transaction rollback on invalid rows.
- `books/tests.py` — add Manual Journal draft create/detail/edit/publish round-trip coverage.
- `frontend/js/forms.js` and `books/static/books/js/forms.js` — fix Manual Journal Notes lookup, attachment validation/error handling/retry behavior, and statement import account/file validation.
- `frontend/js/pages.js` and `books/static/books/js/pages.js` — fix account filtering, expose statement downloads, align import behavior with CSV support, and avoid repeated Banking render handlers.

The `forms.js` copies were byte-for-byte identical in the original working tree. On the target branch, the source and served copies differ in pre-existing sections; the Banking and Manual Journal fixes were verified independently in each copy.

## Database and API changes

- Migration `0079_bank_statement_original_upload` adds a nullable-by-blank `FileField` to `BankStatementBatch`; it follows the target branch's existing `0078` migration, is additive, and does not change existing statement records.
- `POST /api/banking/statement-import/` now requires an explicit bank account in the authenticated user's organization and accepts CSV files up to 25 MB.
- `GET /api/statement-batches/<id>/download/` streams the stored original only when the batch and bank account belong to the user's organization.
- No production database migration or API deployment was performed.

## Validation and tests

- 32 targeted Django tests passed, including the Banking import safety tests and Manual Journal draft regression.
- A follow-up focused run of 3 Manual Journal tests passed.
- On the push branch based on the latest target `main`, 6 focused Django tests passed (5 Banking safety cases and the Manual Journal draft round-trip); the branch migration applied in the test database.
- `makemigrations --check --dry-run` reported no model/migration drift.
- Python syntax diagnostics, Node syntax checks, and `git diff --check` passed.
- Browser verification confirmed account filtering, CSV import with an explicitly selected account, original statement persistence and authenticated download (HTTP 200 with the exact uploaded bytes), Quick Categorize Back/Cancel, and Manual Journal create/upload/reopen/edit/publish flows.
- The isolated test organization had no branches, so a populated Branch selection was not exercised. Browser download navigation was blocked by the test harness; an authenticated same-origin fetch verified the response and contents instead.

## Scope and remaining verification

- No frontend/backend document-generation modules, transaction calculations, database records outside isolated test databases, or production infrastructure were intentionally changed.
- Full Sales/Purchase PDF behavior and every Banking submodule were not part of this verification.
- AWS deployment, production migration, and production behavior remain unverified.
- The worktree contains unrelated pre-existing modifications and deleted reference screenshots. They were not reverted or included in this report's change list.

## Safe deployment instructions

1. Review and commit only the intended Banking/Manual Journal files; do not stage the entire worktree.
2. Deploy first to a non-production environment with a database backup and confirm `MEDIA_ROOT` is configured, writable, and backed up appropriately.
3. Apply the additive migration with `python manage.py migrate`, then verify the import, organization-scoped download, and Manual Journal flows using test accounts.
4. Promote through the normal approval process only after staging verification. No production deployment is implied by these changes.

## Rollback

If application behavior regresses, roll back the application release using the normal release procedure while preserving the database and uploaded statement files. The added column is nullable and can normally remain unused by the prior release. Reverse the migration only after a database backup and confirmation that no uploaded originals need to be retained; do not delete stored statement files as part of an application rollback.

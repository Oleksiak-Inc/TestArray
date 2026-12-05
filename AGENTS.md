# Agent instructions

## Tests

- Do not create, modify, regenerate, or run automated tests, test fixtures, snapshots, or test-specific configuration unless the user explicitly asks for tests in the current request.
- This restriction applies even when adding tests would normally be considered best practice or part of verification.
- Do not recreate tests that were removed from this project.
- Files under application modules whose names contain `test` may be production code; do not remove or change them as tests without checking their contents and role.

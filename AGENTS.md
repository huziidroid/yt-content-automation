# Engineering conventions

Keep the local studio simple and readable. Keep new behavior with the feature that owns it. Follow [the architecture decision](docs/decisions/0001-temporal-and-postgresql.md) for durable work. Do not send footage to a third party unless the user explicitly chooses an external operation.

- Keep API, worker and UI changes small. Reuse public module interfaces. Add Alembic migrations for schema changes.
- Review database query plans and benchmark queue and processing changes with realistic media. Record input length, hardware, cache state and failures alongside results.
- Get an independent review of changes before release. Include concurrency, resource use, error handling and user-visible results.
- Run `make check` and the relevant end-to-end tests. Run `make types` after API changes.
- Keep local credentials, weights, exports, logs and recordings out of version control. Preserve originals and avoid changes to unrelated projects.

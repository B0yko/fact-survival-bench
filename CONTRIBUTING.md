# Contributing to fact-survival

Use [uv](https://docs.astral.sh/uv/) and the Node.js version in the [installation instructions](README.md#install).

```sh
uv sync --locked
uv run --locked fact-survival setup-node
make lint test test-no-node check
```

Setup downloads dependencies. The checks use the local corpus. `make check` compares the results and generated README blocks without writing them. The no-Node suite exercises the server's fallback separately.

For a matcher bug, include a minimal page, its facts file and the extracted text. Identify the expected label, table cell or URL, not just the value. Add a nearby wrong answer to show the fix does not accept a mismatched anchor. Keep controls out of the denominator.

For a new snapshot, document its source, licence, retrieval date and selection rule. Remove personal data and add a row in [the licence table](fixtures/LICENSES.md). Declare facts before comparing extractors. For an intentional result change, review the diff from `make results` and explain which declarations moved and why.

Do not submit private pages, agent credentials or sensitive URLs. See [SECURITY.md](SECURITY.md).

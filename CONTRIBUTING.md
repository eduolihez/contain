# Contributing

Issues and pull requests are welcome.

```
pip install -e ".[dev]"
ruff check .
pytest
```

- Keep pull requests small and add a test for new behavior.
- Contain stores hashes and metadata only, never message content. Changes that
  store more need a clear reason in the pull request.
- Don't commit tokens or `.env` files.

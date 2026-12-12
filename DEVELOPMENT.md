# Development

## Requirements

- Python 3.14.2 (selected by `.python-version`)
- [uv](https://docs.astral.sh/uv/)

The development environment pins Home Assistant to `2026.11.3`. This is
important because `history.py` uses Recorder statistics APIs whose signatures
can change between Home Assistant releases. Dependencies declared by the
integration manifest (`aiohttp` and `icalendar`) are also installed locally.

## Setup

```shell
uv sync --locked
```

## Checks

```shell
uv run ruff check .
uv run pytest
```

Ruff currently enforces basic syntax/undefined-name checks; broader lint rules
and type checking can be enabled as existing code is brought into compliance.

To produce a coverage report when adding or extending tests:

```shell
uv run pytest --cov --cov-report=term-missing
```

Tests must not make live requests to holiday providers. Use deterministic
fixtures or mocks for external data.

## Home Assistant compatibility

Check the current Home Assistant developer documentation before relying on
Home Assistant APIs. In particular, verify changes to Recorder APIs used by
`history.py` against the pinned development version. Keep tariff period
selection and validation in `tariff_engine.py`; provider I/O belongs in
`providers/` and shared update orchestration belongs in `coordinator.py`.

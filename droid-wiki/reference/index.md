# Reference

Active contributors: LanPZ, Lan-io

## Purpose

Lookup pages for settings, file schemas and dependencies. Read these when you need an exact key name, field or version pin. For the reasoning behind them, see the linked system and background pages.

## Pages

| Page | What it covers |
| --- | --- |
| [Configuration](configuration.md) | Every `config/settings.yaml` key, `AION_DATA_ROOT`, `config/license.json`, gitignored files |
| [Data models](data-models.md) | JSON files under `data/`, `analysis.json`, `registration.xlsx` columns, cockpit SQLite tables |
| [Dependencies](dependencies.md) | Runtime pins, banned libraries, frontend and dev tools |

## Related pages

- [Data contract](../primitives/data-contract.md): the rules behind the file layout.
- [Platform services](../systems/platform-services.md): config loading, license and thresholds in context.
- [Licensing and data root](../features/licensing-and-data-root.md): how the two features behave end to end.
- [Dependency freshness](../cleanup-opportunities/dependency-freshness.md): which pins are aging.

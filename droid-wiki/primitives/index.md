# Primitives

Active contributors: LanPZ, Lan-io

Three ideas sit under everything else in AI-OM-Platform: which devices exist, what we collect from them, and where the results are written. Collection, parsing, analysis and the cockpit all read from these.

```text
docs/device-inventory.json --> profiles (what to run) --> raw/ + data/ (what was seen)
                                                              |
                                              analysis.json, reports, cockpit index
```

| Page | What it covers |
| --- | --- |
| [Device inventory](device-inventory.md) | The device list, its field rules, and which devices a batch picks |
| [Profiles](profiles.md) | basic (frozen), standard, deep; success criteria and per-vendor command tables |
| [Data contract](data-contract.md) | Directory layout, truth files, and the section JSON files |

Related pages:

- [Collection engine](../systems/collection.md) runs profiles against inventory devices.
- [Parsers](../systems/parsers/index.md) turn raw text into section JSON.
- [Analysis](../systems/analysis/index.md) reads the contract and writes `analysis.json`.
- [Data models](../reference/data-models.md) has detailed JSON schemas.
- [Glossary](../overview/glossary.md) defines the terms used here.

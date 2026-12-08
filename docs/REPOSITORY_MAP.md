# Golden Trade X — Mapa del repositorio

Inventario de la revisión base [3934219](https://github.com/VladPhil92/Golden-Trade-X/commit/393421950d6e56302c2a15ffaa15c8aec3251b51): 614 archivos versionados, 32 directorios, sin árbol truncado. No incluye los archivos de documentación agregados por esta revisión. Este índice cubre cada directorio del corte, sin reescribir artefactos congelados ni modificar código solo para aumentar la cantidad de cambios.

## Capas principales

| Carpeta | Archivos en el corte | Función |
|---|---:|---|
| [.github](../.github/README.md) | 20 | CI, seguridad, gobernanza y automatización |
| [MQL5](../MQL5/README.md) | 45 | EA, includes y scripts de verificación MetaTrader |
| [config](../config/README.md) | 41 | Contratos, políticas, presets y catálogo de capacidades |
| [dashboard](../dashboard/README.md) | 2 | Visualización offline CSV/JSON |
| [data](../data/README.md) | 23 | Artefactos retenidos de revisión y congelación; no modificar |
| [docs](../docs/README.md) | 140 | Especificaciones, guías, auditorías y Plan Maestro |
| [scripts](../scripts/README.md) | 177 | Implementación Python y tooling |
| [tests](../tests/README.md) | 156 | Regresiones sintéticas y contratos |

## Todos los directorios (incluye archivos descendientes)

| Ruta | Archivos |
|---|---:|
| [`.github`](../.github/) | 20 |
| [`.github/scripts`](../.github/scripts/) | 4 |
| [`.github/workflows`](../.github/workflows/) | 14 |
| [`MQL5`](../MQL5/) | 45 |
| [`MQL5/Experts`](../MQL5/Experts/) | 2 |
| [`MQL5/Experts/GoldenTradeX`](../MQL5/Experts/GoldenTradeX/) | 2 |
| [`MQL5/Include`](../MQL5/Include/) | 24 |
| [`MQL5/Include/GoldenTradeX`](../MQL5/Include/GoldenTradeX/) | 24 |
| [`MQL5/Scripts`](../MQL5/Scripts/) | 19 |
| [`MQL5/Scripts/Tests`](../MQL5/Scripts/Tests/) | 19 |
| [`config`](../config/) | 41 |
| [`config/intelligence`](../config/intelligence/) | 2 |
| [`config/research`](../config/research/) | 8 |
| [`dashboard`](../dashboard/) | 2 |
| [`data`](../data/) | 23 |
| [`data/research`](../data/research/) | 23 |
| [`data/research/calendar-freeze`](../data/research/calendar-freeze/) | 4 |
| [`data/research/calendar-review`](../data/research/calendar-review/) | 3 |
| [`data/research/calendar-sources`](../data/research/calendar-sources/) | 7 |
| [`data/research/calendar-sources/v1`](../data/research/calendar-sources/v1/) | 7 |
| [`data/research/environment-freeze`](../data/research/environment-freeze/) | 4 |
| [`data/research/environment-freeze/XM`](../data/research/environment-freeze/XM/) | 4 |
| [`data/research/environment-freeze/XM/BTCUSD`](../data/research/environment-freeze/XM/BTCUSD/) | 2 |
| [`data/research/environment-freeze/XM/GOLD`](../data/research/environment-freeze/XM/GOLD/) | 2 |
| [`data/research/environment-review`](../data/research/environment-review/) | 5 |
| [`data/research/environment-review/XM`](../data/research/environment-review/XM/) | 5 |
| [`data/research/environment-review/XM/BTCUSD`](../data/research/environment-review/XM/BTCUSD/) | 2 |
| [`data/research/environment-review/XM/GOLD`](../data/research/environment-review/XM/GOLD/) | 2 |
| [`docs`](../docs/) | 140 |
| [`docs/audits`](../docs/audits/) | 2 |
| [`scripts`](../scripts/) | 177 |
| [`tests`](../tests/) | 156 |

## Raíz

- [`.coveragerc`](../.coveragerc)
- [`.env.example`](../.env.example)
- [`.gitattributes`](../.gitattributes)
- [`.gitignore`](../.gitignore)
- [`CHANGELOG.md`](../CHANGELOG.md)
- [`CONTRIBUTING.md`](../CONTRIBUTING.md)
- [`LICENSE`](../LICENSE)
- [`README.md`](../README.md)
- [`SECURITY.md`](../SECURITY.md)
- [`requirements.txt`](../requirements.txt)

## Relación entre implementación y validación

MQL5 es el EA de ejecución existente; scripts Python producen investigación reproducible, contratos y reportes; config contiene políticas y entradas, data preserva artefactos, dashboards visualizan formatos soportados, tests y workflows validan software. Ninguno de estos índices autoriza operaciones. [Estado verificable](GTX_IMPLEMENTATION_STATUS.md) · [Capacidades](CAPABILITY_INDEX.md).

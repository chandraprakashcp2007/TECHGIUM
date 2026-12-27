# Third-party material

Checked on 2026-12-26 from the installed package data and the publishers' pages. HEALTHHALO's own code has
[no licence yet](docs/decisions/0006-licence.md).

## In this repository and the Docker image

| Material | Licence | Condition |
|---|---|---|
| ISU-ILCC recordings, reduced, in `data/processed`, and the models and results made from them | CC BY 4.0 | [Credit and list of changes](data/processed/isu_ilcc_rpt/ATTRIBUTION.txt) |
| Results from two Zhu cells ([Zenodo 6379166](https://zenodo.org/records/6379166)) | CC BY 4.0 | Credit. The recordings are not included |
| Results from CALCE CS2_8 | None stated | Only our error figures are included. The data is not |
| three.js 0.188.0 in `healthhalo/web/vendor` | MIT | [Notice kept](healthhalo/web/vendor/three-LICENSE.txt) |

Drawings, the motorcycle, icon, sounds and screenshots were made for this project from code. Fonts are the
viewer's own system fonts; none are shipped. Publication data in the literature table is limited to facts:
title, first author, venue, year and DOI.

## Python packages, installed separately

| Licence | Packages |
|---|---|
| MIT or MIT-0 | annotated-doc, annotated-types, anyio, asn1crypto, scramp, argon2-cffi, argon2-cffi-bindings, cffi, fastapi, h11, narwhals, pydantic, pydantic-core, PyYAML, typing-inspection |
| BSD | click, cloudpickle, colorama, idna, joblib, numpy (also 0BSD, MIT, Zlib, CC0), pandas, pycparser, pyserial, python-dateutil, scikit-learn, scipy, pg8000, starlette, threadpoolctl, uvicorn |
| Apache-2.0 | cryptography (or BSD), opentelemetry-api, sherpa-onnx (optional), tzdata |
| PSF-2.0 | typing-extensions |

Only for testing: httpx, httpcore (BSD), iniconfig, pluggy, pytest, ruff (MIT), packaging, Pygments (BSD),
certifi (MPL-2.0, unmodified). [uv.lock](uv.lock) has the exact versions.

## Not shipped, downloaded by the user

| Material | Licence | Condition |
|---|---|---|
| Speech recognition and voice models | [Listed with each model](docs/ai-models.md) | **The voices are non-commercial** and may not be used in a product |
| Arduino OneWire library | Open source, terms in its files | Installed by the Arduino IDE |

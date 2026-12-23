# Official SHACL shapes, copied unchanged on 23 Dec 2026

SHACL shapes are rules that a metadata record must follow.

| File | Source |
|---|---|
| `healthdcat-ap-r9-non-public.ttl` | HealthDCAT-AP Release 9 (European Commission draft specification), https://data.health.europa.eu/healthdcat-ap/releases/release-9/, file `non-public-shapes.ttl` |
| `dcat-ap-3.0.1-base.ttl` | DCAT-AP 3.0.1, https://semiceu.github.io/DCAT-AP/releases/3.0.1/html/shacl/shapes.ttl |

Copyright European Union, reused under CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/).

One rule in the HealthDCAT-AP file has no `sh:path`, which stops the validator.
`tests/test_reuse_metadata.py` corrects it in memory. The file is unchanged.

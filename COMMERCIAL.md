# Licensing

`sigring` is **source-available** under the [PolyForm Noncommercial License 1.0.0](LICENSE). It is *not* an OSI-approved open-source licence.

**Free:** personal use (research, experiments, testing, study, hobby projects without an anticipated commercial application), and use by charities, educational institutions, public research organisations and government institutions.

**Additional evaluation permission (granted by the licensor):** anyone, including companies, may build, run, test and benchmark the software for up to 30 days solely to evaluate it, with no fee. Continued use after evaluation in a commercial setting needs a commercial licence.

**Commercial use** (including use inside a for-profit company's products, services, trading or internal pipelines beyond the evaluation above) requires a separate commercial licence. Contact: metapozza@proton.me

## What to evaluate

Run `python -m sigring.eval` on your own data (see [docs/EVALUATE.md](docs/EVALUATE.md)). It reports, on your ticks, how often float pipelines are wrong, how many windows sigring proves exact, whether results are bit-identical, and the cost per tick. Bring the report to the licensing conversation: it shows what the licence is worth for your data.

## Licence types

| Licence | For | Covers |
|---|---|---|
| Commercial | a company using sigring internally: research pipelines, trading, risk, surveillance, model validation | production use of the Rust crate and the Python package on the agreed scope |
| OEM | a company shipping sigring inside a product or service sold to others: data vendors, analytics and database platforms | redistribution as part of that product |

Either licence can add, by agreement:

- support and bug-fix priority;
- builds for your targets with a recorded determinism fingerprint (`fingerprint` of `WindowSig`), so audit and replay can check the exact binary behaviour;
- help with quantisation, ring choice and guard coverage on your data.

Terms and fees are agreed case by case. Contact: **metapozza@proton.me** (Matteo Pozza).

Contributions: by submitting a contribution you grant the maintainer the right to license it under these and any other terms (including commercial licences).

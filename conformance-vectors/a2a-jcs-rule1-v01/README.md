# `a2a-jcs-rule1-v01` — Agent Card field-presence vectors

Layer **B** of the Agent Card canonicalization corpus: spec section 8.4.1 **rule 1**
(field presence and default-value handling). Layer A — RFC 8785 canonicalization
proper and the `signatures`-exclusion rule — is `conformance-vectors/a2a-jcs-v01`
(a2aproject/a2a-tck#228).

## Why this corpus is separate

Rule 1 is under-determined as written for one case: a **REQUIRED** field that is
**absent from the input**. The section says REQUIRED fields "MUST always be present,
even if the field value matches the default", which reads as an obligation to
materialise them; it does not say what an implementation canonicalises when the input
does not carry them. Discussion: a2aproject/A2A#2122.

Until 2026-10-12 the section's own worked example was itself an instance of that case:
it omitted four REQUIRED fields (`supportedInterfaces`, `version`, `defaultInputModes`,
`defaultOutputModes`) and printed a canonical form without them. It was replaced
(a2aproject/A2A#2319, closing a2aproject/A2A#2318) by a valid card that carries every
REQUIRED field, so **the example no longer decides the question either way** — it is
reproduced identically under both resolutions. The question is now carried by `s2` in
the Layer C corpus and by `R1-003`/`R1-004` and `R1-006` here, all of them synthetic
inputs.

A byte-level corpus cannot decide that question, and it should not pretend to. What it
can do — and what this corpus does — is **pin the bytes each candidate resolution
implies**, as one expectation per resolution, so that whichever wording is adopted
already has its result recorded.

## Reading the vectors

Each vector carries a `resolution` field naming the reading it encodes:

| resolution | meaning |
|---|---|
| `presence-preserving` | Keep what the input carried; drop a non-REQUIRED empty repeated field per rule 1; do **not** materialise absent REQUIRED fields. |
| `inject-required-defaults` | Materialise the REQUIRED set before canonicalization, unconditionally (`""` / `[]` per type). |
| `strict-presence-validation` | Refuse an input lacking REQUIRED fields (`MUST-REJECT`). |

Vectors are grouped in **pairs with the same input** (`R1-006`/`R1-002`,
`R1-003`/`R1-004`) whose expectations are mutually exclusive: exactly one of each pair
applies once the wording is settled. `R1-REJECT-005` carries the third reading.

Because of that, **this tree is not consumable by a runner that requires every vector to
pass**: a pair's two expectations cannot both hold, and which one holds is a decision
about the wording, not about the bytes. A consumer selects the resolution in force and
enrols the vectors carrying it (plus `R1-REJECT-005` when the wording is
`strict-presence-validation`), which is why no corpus-wide digest over all six vectors is
published here.

`R1-001` is a control on the corpus setup itself: its input is the section's **current**
worked example (post-a2aproject/A2A#2319) and its expected bytes are, byte for byte, the
canonical form the specification prints for that card — 431 bytes, `27aa442d…`, which
both oracles produce and which `a2a-sdk` 1.2.1 and `@a2a-js/sdk` 1.3.0 also produce
through their own canonicalizers (measured 2026-12-09).

Because the card carries every REQUIRED field and no value sitting at a type default,
the two resolutions coincide on it, so it is not a pair member, and it does **not**
separate rule 1 from `prune-empty` either: those agree here too. What it separates is
`served-as-is`, which keeps the non-REQUIRED empty `capabilities.extensions` and gives
447 bytes. A reading that also drops `false`/`0` would give 370, but no implementation
ships that. The pre-#2319 fragment, whose bytes are no longer printed anywhere, is
`R1-006`.

## Settled names

The two resolutions above are the two rule-1 readings under discussion in
a2aproject/A2A#2122, which now names them directly. The mapping is recorded here so the
corpus and that discussion share one vocabulary:

| this corpus | a2aproject/A2A#2122 | wording |
|---|---|---|
| `presence-preserving` | `rule-1-served-scope` | "The rules apply to the fields present in the JSON being signed or verified. A field absent from that JSON MUST NOT be added." |
| `inject-required-defaults` | `rule-1-descriptor-scope` | The REQUIRED set is applied against the descriptor, so an absent REQUIRED field is materialised at its type default. |
| `strict-presence-validation` | not adopted | An input lacking REQUIRED fields is refused. |

The vectors are unchanged, and so are their digests: they pin bytes, and the bytes of
each resolution are the same under either vocabulary. `MANIFEST.json` carries the same
mapping in `settled_reading.names` for machine use.

Where every card carries every REQUIRED field — the `s0` and `s1` groups of the Layer C
corpus (a2aproject/a2a-tck#246) — the two rule-1 readings coincide. The divergence is
confined to inputs with an absent REQUIRED field, which is `R1-003`/`R1-004` here and
the `s2` group there.

## Two stages, not one

`expected.canonical_utf8_hex` is the result of **rule 1 processing followed by RFC
8785 canonicalization** — not JCS alone. `capabilities.extensions: []` in `R1-001`'s
input is dropped by rule 1 before JCS runs, which is why the raw input canonicalizes
to something else. Vectors that conflate the two stages measure the wrong thing.

## Oracles

Every expected byte string was produced by two independent implementations, and both
agree exactly:

- `rfc8785` (PyPI, 0.1.4)
- `gowebpki/jcs` (Go, v1.0.1)

Cross-checks independent of those oracles:

- The Layer A author (a2aproject/a2a-tck#228) re-canonicalized all four expected outputs
  under that corpus's canonicalizer on 2026-10-05; each re-canonicalizes to itself.
- `R1-001`'s expected bytes are, byte for byte, the canonical form the specification
  prints for its own worked example (section 8.4.1, as replaced by
  a2aproject/A2A#2319), so the corpus setup is checkable against the spec text and not
  only against implementations.
- `R1-001`'s expected bytes were reached independently by official SDK canonicalizers on
  the same input: `a2a-sdk` 1.2.1 (`MessageToDict` -> `_clean_empty` -> JCS) and
  `@a2a-js/sdk` 1.3.0 (`canonicalizeAgentCard`), both 431 / `27aa442d…`, and by a2a-go's
  re-serializing path at `a2a-go/v2` `1f826801`, 2026-12-09. What does **not** reach them
  is a2a-go's shipped resolver path, which canonicalizes the served bytes and gives 447.

Provenance of the spec facts used here: `docs/specification.md` at commit
`33e0c1a62d5d` (2026-12-04), section 8.4.1 rule text unchanged since `f63dbb482719`,
worked example as replaced by a2aproject/A2A#2319 (`blob 213a988862c0`); the REQUIRED
set is transcribed from the proto annotations in `specification/a2a.proto` (`AgentCard`),
not from prose.

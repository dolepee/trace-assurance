# Trace Assurance | standalone reviewer kit
A focused, offline verification kit for the recorded two-queue agent delivery, pre-dispatch guard and scoped recovery experiments.

## Judge in under two minutes (no login)

- Open the [no-login Trace Assurance site](https://trace-assurance.dolepee.com/) with distinct [Replay](https://trace-assurance.dolepee.com/replay/), [Recovery](https://trace-assurance.dolepee.com/recovery/), [Evidence](https://trace-assurance.dolepee.com/evidence/) and [Verify](https://trace-assurance.dolepee.com/verify/) pages, or open the full [judge-replay.html](judge-replay.html) locally, or rebuild `python -B build_judge_replay.py . --p8 --p9 > judge-replay.html`. Inspect the six actual P9 recovery cases, 11 actual P8 pre-dispatch cases and original P6 fault/correction with clearly labeled synthetic boundary control. The replay logic is self-contained and makes no live model or Sentry calls.
- Run `python -B verify_all.py` for 72 standard-library unit tests plus the recorded P6, P7, P8 and P9 structural verifier checks. No API key, model or Sentry login.
- [Challenge article](https://dev.to/qdee/two-tool-calls-five-green-spans-the-wrong-queue-2kf) · [Original demo (before P8/P9)](https://youtu.be/asYQ-IsTDkY).

The public website is five independent HTML routes. To reproduce its static bundle from the exact verified offline reviewer, run `python -B build_site.py . pages-build` into a fresh directory. The existing single-file offline reviewer remains unchanged; only the Replay route executes its original embedded scripts. Run `python -B -m unittest -v test_site` for the route and evidence-preservation checks.

The replay's P8 and P9 panels are deliberately scoped to their separate local actual cohorts. The separate P7/P8/P9 hosted graph and gate detail observations are recorded below; these are not live calls from the replay.

Recompute the actual recorded synthetic two-queue experiment in ordinary Python 3.12; the verifier and core tests are standard-library only and require no install, network, API key, account, model or Sentry access.

```sh
python -B p5/assure_p5.py evidence/p6-native-minimized.json --compare-recorded-pair
python -B p5/assure_p5.py evidence/p6-native-minimized.json --run 0
python -B p5/assure_p5.py evidence/p6-native-minimized.json --run 1
python -B inspect_delivery.py
python -B -m unittest -v test_inspect_delivery
cd p5
python -B -m unittest -v test_native_delivery_receipt test_rc7_receipt_binding test_rc8_canonical
```

Expected pair exit 0 means the exact two recorded evidence structures give their expected delivery verdicts. Single-run exit 0 verifies exact scoped delivery, exit 1 is a confirmed discrepancy and exit 2 is unsupported or insufficient evidence. Fault is expected exit 1; corrected run 0. Structural verification does NOT authenticate untrusted imported files, establish independently that the recorded events happened, or independently contact Sentry. A party able to rewrite the entire witness and its digests can construct a false record. `--run` certifies delivery structure only, not outer answer flags; pair mode validates answer projection and metadata consistency, matching initial request digest, callback fixture mapping and separate trace identities. It does not certify arbitrary timing/model/runtime claims. Unsupported message projection roles/fields, malformed numeric types, duplicate callback text IDs and invalid captured binding states are rejected as unknown, even when other recorded digests still agree.

The actual saved P6 evidence retains provider and span IDs, per-response usage and hashes but includes only fictional queue response text. The derivative Sentry readback removes private project/account, timestamps, transport journals and links; retains exact IDs and observed fields for comparison with the actual cropped waterfalls. `inspect_delivery.py` shows the direct local callback/result comparison alongside the corresponding Sentry readback agreement. Offline cross-check compares 150 recorded witness-backed field values plus 10 expected model-label fields (not independently present in the minimized native witness); 20 receipt hashes and exact token totals. All 160 altered-field negative controls were rejected. The direct mapping rule alone catches the injected application fault; Sentry supplies independent telemetry and captured response/receipt evidence, not sole detection. Digests of fictional low-entropy values are guessable: never treat this as anonymization.

`p5/pydantic_delivery_adapter.py` is a bounded, nonmutating **local qualification adapter**, not a transparent production observer. It intentionally throws on unsupported URL/port/route, additional requests and oversized bodies; it must only be used with the documented supported fixture. Streaming, arbitrary providers, retries, multiple calls and additional spans are outside scope. Native runtime and hosted sender excluded. The raw wire boundary now uses strict bounded UTF-8 JSON: duplicate keys and nonfinite values are rejected before inner request dispatch, and an invalid response or interruption invalidates the run before it can certify. The observer never rewrites accepted outgoing bytes. Optional adapter and wire mock tests (`test_rc5_adoption test_rc8_wire`) require `httpx==0.28.1`; the core command/tests do not. These mock tests make no real network request.

## Fresh P7 replication and hosted graph verification

The same frozen 16-workflow local benchmark was repeated with the same pinned Qwen3-4B runtime, not 16 new distinct cases. It produced 32 actual model calls, 16 green ordinary SDK graphs and 80 spans; the direct mapping and Trace Assurance agreed on four controlled misdeliveries and twelve exact deliveries. The actual model usage was 8,110 input plus 767 output tokens (8,877 total). Twelve answers were semantically correct, three incorrect and one unclassified; none met strict A/B format. The owner transmitted the exact 30 privacy-minimized native envelope frames once (30 HTTP 200 responses, no retries); original span identity and capture timestamps were preserved, while the transport `sent_at` reflected the actual transmission. A separately observed signed-in Sentry Explore view contained all 16 exact trace IDs and five spans per trace (80 total). This is hosted graph readback, not an assertion that every custom digest/attribute was independently matched in the hosted view. See [fresh P7 summary](evidence/p7-fresh-indexed-summary.json).

## P8: pre-dispatch delivery guard

The original P6 check was retrospective. The P8 controlled synthetic experiment put a narrowly scoped **local** guard at the last outgoing request boundary, after the proposed tool-result pairing and before the provider transport. It uses independent finished local Sentry SDK span receipts plus provider/callback identity and projected delivery digests. The guard does not rewrite payloads, and no remote Sentry lookup is required to block a bad send.

| Actual P8 prospective outcome | Workflows | Actual second provider dispatch |
| --- | ---: | ---: |
| Controlled wrong-result payload, blocked mismatch | 4 | 0 |
| Correct result but deliberately altered local telemetry snapshot, blocked unknown | 2 | 0 |
| Correct result and receipts, allowed | 5 | 5 |

Eleven actual local Qwen3-4B workflows made 22 prospective model requests, of which **16 reached the provider**; all five allowed workflows had a semantically correct answer, but none obeyed the strict one-letter A/B format. No answer was produced or scored for six blocked follow-up requests. The actual local SDK captured 55 spans: 11 roots, 22 tool spans and 22 chat **attempt** spans. Six chat attempts were errors with no provider response or token attributes. Actual provider usage was 3,873 input plus 480 output tokens (4,353 total). Two telemetry-only controls used a correct candidate payload and an independently valid original local snapshot, then deliberately removed one receipt or changed one parent in a separate snapshot copy. Those are controlled local observation-integrity faults, not evidence of an actual Sentry server failure. This opt-in fail-closed policy trades availability for assurance.

The owner subsequently transmitted all 16 exact privacy-minimized P8 frames once (16 HTTP 200 responses, no retry). A separately observed signed-in Sentry Explore view contained all 11 exact trace IDs and five spans per trace (55 spans), displaying the original capture time. This establishes hosted graph indexing. Independent signed-in detail readback also matched all eleven exact trace/gate span identities and the custom decision, reason, dispatch-authorized Boolean and span status: four BLOCK_MISMATCH/delivered_result/false/error, two BLOCK_UNKNOWN/callback_telemetry/false/error, five ALLOW/exact_scoped_pre_dispatch/true/ok. All six blocked gate spans had no native response ID or normal token-usage fields, while the five allowed spans had response IDs and second-call usage matching the local values. A response model label alone may appear even for a blocked attempt; it is not proof of a provider response. These were reported UI observations, not a full all-span/raw-message comparison. Sentry retained the locally computed guard evidence; it did not compute the decision or independently validate underlying content. The exact local gate attributes/statuses and actual provider dispatch counts remain in the P8 local evidence. Across the fresh P7 and P8 graphs, the independently observed row counts cover 27 distinct traces and 135 spans. See [P8 hosted graph summary](evidence/p8-hosted-graph-summary.json).

The direct ID-to-result map matches the data-delivery verdict. Sentry adds independent local span identity, ancestry, response and usage evidence; it is not the sole detector and cannot independently know whether a digest corresponds to true content. We do not infer production prevalence or arbitrary provider support.

Run all standard-library checks in one command from repository root: `python -B verify_all.py`. The P7 component checks pinned recorded summary consistency; it does not contact Sentry. To inspect only P8:

```sh
python -B p5/verify_p8.py
cd p5
python -B -m unittest -v test_p8_predispatch
```

The offline command recomputes the exact recorded scoped decisions, named direct comparator, original/altered telemetry controls, local SDK gate states and actual provider count from the two pinned safe projections. It reconstructs the earlier gate boundary from sealed callback/request/response events; it does not re-run a model, authenticate arbitrary rewritten files, or query Sentry. Both projection file SHA-256 hashes are pinned in the verifier. The evidence was regenerated from all eleven immutable per-attempt records after discovering that a convenience aggregate reused a mutable SDK snapshot list across rows; the originals and actual counts/decisions were retained, no model rerun was performed, and the future private runner deep-copies those per-attempt snapshots. The public source contains the portable gate, replay verifier and minimized proof, not the private native runtime, transport sender, credentials or raw provider messages. Digests of fictional values remain guessable and are not anonymization.

## P9: scoped recovery before provider dispatch

P9 is a distinct six-workflow controlled local experiment. It tests recovery rather than changing the earlier P8 guard-only evidence. When two distinct native callback results are transposed, the bounded recovery can reconstruct the intended candidate, re-run the scoped guard and dispatch only if the repaired candidate is qualified. A healthy candidate is unchanged. If independent callback telemetry is missing or has the wrong parent, the guard fails closed instead of guessing.

| Actual local P9 outcome | Workflows | Actual second provider dispatch |
| --- | ---: | ---: |
| Deliberate two-result transposition repaired before dispatch | 2 | 2 |
| Healthy candidate allowed unchanged | 2 | 2 |
| Controlled local telemetry-only UNKNOWN, no repair attempted | 2 | 0 |

The two repaired requests matched the original healthy request bytes in the retained private native evidence. The public projection preserves their candidate, repaired and original SHA-256 values, exact result/identity mappings, local gate details and actual provider dispatch evidence; the public verifier checks digest equality and typed recorded structure, not independent raw-byte reproduction of the withheld request bodies. Six native workflows made 12 prospective model requests, of which 10 reached the provider. They produced 30 genuine local SDK spans (six roots, twelve tool spans and twelve chat attempt spans), with actual model usage of 2,472 input + 272 output = 2,744 tokens. All four allowed workflows selected the correct queue semantically; none met the strict one-letter A/B output requirement. No answer was produced or scored for the two blocked second requests.

The direct ID-to-result map catches the deliberately swapped candidate too; P9 is not proof that Sentry alone detects or repairs the fault. The two UNKNOWN cases deliberately changed a separate local observer snapshot (removed callback receipt or wrong parent), not a hosted Sentry outage. It is a bounded opt-in fail-closed recovery policy; no production-wide recovery, causal latency or confidentiality claim. The original private full request bodies, raw prompts, tool outputs, owner details, credentials and telemetry sender are not in this release. Hashes of low-entropy fictional values are guessable, not anonymization.

A separate signed-in Sentry readback in the existing private Sentry project matched the exact rendered set of all 30 span IDs across six P9 traces, and all six gate decisions, reasons, dispatch flags, statuses, candidate/recovery digests and repaired-digest presence or absence. Both deliberate transpositions read back BLOCK_MISMATCH → RECOVERED_BEFORE_DISPATCH → ALLOW (ok); two healthy candidates ALLOW / NOT_ATTEMPTED (ok); two UNKNOWN cases BLOCK_UNKNOWN / callback_telemetry / NOT_ATTEMPTED (error, dispatch false). The blocked attempts lacked response IDs and normal usage; all four allowed second-call provider response IDs and input/output/total token values matched (284/8/292, 284/8/292, 283/8/291, 283/8/291; cache 0). Across the separate fresh P7/P8/P9 cohorts there were 33 distinct hosted traces and 165 spans, excluding the earlier P6 pair. This is exact rendered span-ID and scoped gate-detail readback, not a full raw-message or all-span-attribute audit. The offline verifier checks the local digest projection, not live Sentry.

The P9 local portable verifier and scoped pure recovery helper are in `p5/`; the exact public-safe projection is [evidence/p9-local-recovery-evidence.json](evidence/p9-local-recovery-evidence.json), SHA-256 `6b6baf9e6f40682c2e0c7515ee6227fd42a4b35047eb8fc95af027ae95df608f`.

```sh
python -B p5/verify_p9.py
cd p5 && python -B -m unittest -v test_p9_recovery_projection
```

The P6, P7, P8 and P9 evidence populations are distinct; no aggregate is promoted beyond its recorded scope. The public replay shows only recorded evidence and does not make a live provider or Sentry request.

## Attribution and rights
Written by Abdulqodir Iyanda as a solo project with AI-assisted development. Uses Python standard library and separately the SDK and framework concepts from [Sentry Python Agent Tracing](https://docs.sentry.io/platforms/python/agent-tracing/manual-instrumentation/) and [Pydantic AI](https://github.com/pydantic/pydantic-ai). The real qualification used Pydantic AI 2.83.0, Sentry SDK 3.1.0, local Qwen3 4B and llama.cpp b12892. This minimal offline package does not incorporate their runtime source, models, binaries, package archives or keys. Parallel scope isolation is an existing pattern; [related challenge entry](https://dev.to/nexo_47/two-runs-shared-one-trace-seven-parallel-tools-had-the-wrong-parent-sentry-exposed-both-4ml6) independently demonstrates the problem. The original project software and its associated documentation are licensed under MIT (see LICENSE). The two minimized fictional experiment evidence JSON files are supplied for reproducibility and review, distinct from the software license; no rights to third-party software, model weights or services are granted. No credentials or account access needed. This release contains only the scoped independent verifier, its adapter, tests and minimized recorded evidence; not the complete private agent runtime or a hosted sender.

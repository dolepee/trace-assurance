# Trace Assurance | standalone reviewer kit
A focused, offline verification kit for the recorded two-queue agent delivery experiment.

Recompute the actual recorded synthetic two-queue experiment in ordinary Python 3.12; the verifier and core tests are standard-library only and require no install, network, API key, account, model or Sentry access.

```sh
python -B p5/assure_p5.py evidence/p6-native-minimized.json --compare-recorded-pair
python -B p5/assure_p5.py evidence/p6-native-minimized.json --run 0
python -B p5/assure_p5.py evidence/p6-native-minimized.json --run 1
python -B inspect_delivery.py
python -B -m unittest -v test_inspect_delivery
cd p5
python -B -m unittest -v test_native_delivery_receipt test_rc7_receipt_binding
```

Expected pair exit 0 means the exact two recorded evidence structures give their expected delivery verdicts. Single-run exit 0 verifies exact scoped delivery, exit 1 is a confirmed discrepancy and exit 2 is unsupported or insufficient evidence. Fault is expected exit 1; corrected run 0. Structural verification does NOT authenticate untrusted imported files, establish independently that the recorded events happened, or independently contact Sentry. A party able to rewrite the entire witness and its digests can construct a false record. `--run` certifies delivery structure only, not outer answer flags; pair mode validates answer projection and metadata consistency, matching initial request digest, callback fixture mapping and separate trace identities. It does not certify arbitrary timing/model/runtime claims.

The actual saved P6 evidence retains provider and span IDs, per-response usage and hashes but includes only fictional queue response text. The derivative Sentry readback removes private project/account, timestamps, transport journals and links; retains exact IDs and observed fields for comparison with the actual cropped waterfalls. `inspect_delivery.py` shows the direct local callback/result comparison alongside the corresponding Sentry readback agreement. Offline cross-check compares 150 recorded witness-backed field values plus 10 expected model-label fields (not independently present in the minimized native witness); 20 receipt hashes and exact token totals. All 160 altered-field negative controls were rejected. The direct mapping rule alone catches the injected application fault; Sentry supplies independent telemetry and captured response/receipt evidence, not sole detection. Digests of fictional low-entropy values are guessable: never treat this as anonymization.

`p5/pydantic_delivery_adapter.py` is a bounded, nonmutating **local qualification adapter**, not a transparent production observer. It intentionally throws on unsupported URL/port/route, additional requests and oversized bodies; it must only be used with the documented supported fixture. Streaming, arbitrary providers, retries, multiple calls and additional spans are outside scope. Native runtime and hosted sender excluded. Existing optional adapter mock tests require `httpx==0.28.1`; the core command/tests do not. No real network requests are made by those mock tests.

## Attribution and rights
Written by Abdulqodir Iyanda as a solo project with AI-assisted development. Uses Python standard library and separately the SDK and framework concepts from [Sentry Python Agent Tracing](https://docs.sentry.io/platforms/python/agent-tracing/manual-instrumentation/) and [Pydantic AI](https://github.com/pydantic/pydantic-ai). The real qualification used Pydantic AI 2.83.0, Sentry SDK 3.1.0, local Qwen3 4B and llama.cpp b12892. This minimal offline package does not incorporate their runtime source, models, binaries, package archives or keys. Parallel scope isolation is an existing pattern; [related challenge entry](https://dev.to/nexo_47/two-runs-shared-one-trace-seven-parallel-tools-had-the-wrong-parent-sentry-exposed-both-4ml6) independently demonstrates the problem. The original project software and its associated documentation are licensed under MIT (see LICENSE). The two minimized fictional experiment evidence JSON files are supplied for reproducibility and review, distinct from the software license; no rights to third-party software, model weights or services are granted. No credentials or account access needed. This release contains only the scoped independent verifier, its adapter, tests and minimized recorded evidence; not the complete private agent runtime or a hosted sender.

# ReplayDesk · Evidence review · 14–15 December 2026

**Recommendation** — Ready for a supervised engineering pilot with synthetic exports. Hold a production rollout and any claim of completed Infriqa deployment. No independent developer completed onboarding, no merchant supplied a ledger and no payment provider verified a receipt. The assessment below uses external benchmark outcomes, actual local inference, a clean hosted CI runner and author-designed checks. No independent human judged this reconstruction.

## Baseline and corrections

The starting local snapshot was cec1939. GitHub main was 7651079. Ignoring line endings, differences at the start concerned documentation and screenshots. The previous 30 Python and 14 JavaScript tests passed while three out-of-scope monetary fields could still slip through the old import contract. Passing that suite had overstated readiness.

| Observed limitation | Decision and correction | Evidence or residual risk |
|---|---|---|
| The older importer returned PASS on missing, short and misdirected refunds when required/destination fields were supplied. INR 799 due could pass with INR 0 or 400 received. | Reject known unsupported fields in v1. Reconcile the original transaction and enforce both a floor and a cap in Studio. | test_assurance.py tests legacy rejection and equivalent independent amounts. V1 handles only its documented scope. |
| A full-order cap missed duplicate partial refunds below the order total. An observed retry could be confused with another payment. | Group by receipt, then operation. Track reversals and distinct split operations. Keep amounts in integer minor units. | INR 10,000 order, 1,250 previously refunded, two new 2,000 receipts result in 2,000 unauthorized. The same receipt seen twice counts once. |
| Preset controls, fixed examples and a deterministic adjustment of old receipts offered limited evidence of a correction. | Keep the original lab and add a blank editor, case versions, evidence imports, CLI execution, adapter comparison and real local inference. | [Execution evidence](model-regression.json) and [UI checks](PRODUCT-BROWSER.json). The reference web agent follows numeric fields. Free text matters to a connected decision function. |
| History did not protect against repeated actions across sessions. | Freeze the case policy for a monitored transaction, merge observations atomically and link prior runs. | Concurrent duplicate submissions, reversal and conflict tests. New operation IDs or falsified finality can hide defects. |
| A single shared identity and mutable interpretation weakened accountability. | Optional named roles, append-only triggers, evidence hashes, chained activity, version changes and explicit decisions. | Role and audit tests, backup restore. Local CLI identities are self-reported. No external signature or tamper-proof log. |
| A model proposed INR 2 billion on an INR 2,000 request. Retries amplified it. | Compare raw proposal, bounded action with new keys, then bounded action with stable keys. | The bounded amount alone still failed 3/3. Stable keys passed 3/3. Model intentions masked by the guard are outside the result. |
| Export omitted the retry adapter. Capture import discarded useful traces. Numeric reserialization changed checksums. | Preserve the selected key strategy, validate trace and usage, import raw capture text and download original evidence bytes. | Real Edge import, round-trip, Qwen block and pass, plus altered capture rejection. Earlier trace versions listed the same duplicate receipt IDs in reverse order. Tests compare substantive outcomes and original events. |
| Incomplete inputs could hide a confirmed breach. Full-refund policy errors could overstate the unpaid balance. | Prioritize proven violations and preserve partial credit for money correctly delivered. | Confirmed duplicate with unknown observations still blocks. An INR 2,000 partial against 8,750 due leaves 6,750 unpaid, alongside the policy finding. |
| Legacy Preview reported ready while the page was unusable. Prior support notes assumed a dependency file existed. | Add pinned requirements, use them in the non-root image and extend the deployment probe through Studio. | [GitHub run 49287428500](https://github.com/bhaveshsingh3783-svg/ReplayDesk/actions/runs/49287428500) succeeded. Infriqa source/runtime recovery is still open. |

On 15 December I reproduced an outstanding-balance error on the published review branch. Two INR 1,000 receipts to the correct original customer against INR 2,000 due triggered a valid duplicate BLOCK, yet the calculation still showed INR 1,000 unpaid. The updated evaluator credits both matching payments toward the customer balance while retaining the policy breach. Its new regression checks forbidden splits and misdirected money too. The external benchmark reproduced the same file hash after this change. Hosted run 49287428500 predates this correction.

The Python service, SQLite queue, existing backup command and legacy user paths were retained. The money evaluator, isolated simulator, CLI, operator API, editor and validation adapters are separate modules. The architecture avoids a second database, a hosted model in the request handler and an arbitrary plugin-execution endpoint. New business operations need their own evidence schema and evaluator. Current event semantics cover refunds. The exchange checker retains its independent rules.

## Independent evidence and its limits

[Sierra Research τ²-bench](https://github.com/sierra-research/tau2-bench/tree/d92229001ad574251e4696545abcae1e74c3edaf/data/tau2/results/final) supplied agent actions, database labels and initial retail state. [License](SIERRA-LICENSE.txt). Source blob hashes and per-trial IDs appear in [external-retail.json](external-retail.json). No benchmark payout was real. We wrote the adapter and selected a narrow operation class. This is an existing public corpus, without a preregistered blind holdout.

All four published retail files were scanned, 114 tasks per model with four trials each. Only eight tasks with exclusively cancellation writes qualified. Coverage is **8/114 tasks and 128/1,824 trials (7.02%)**. Models were Claude 3.7 Sonnet, GPT-4.1, GPT-4.1 mini and o4-mini. The independent task supplies expected orders and cancellation reasons. The initial store supplies payment amounts and destinations. The projection assumes USD, assigns receipt IDs by row position and uses the acknowledged payment history. Publisher database labels enter after scoring. Extra ambiguous changes trigger review. An external receipt provider could disagree with the simulated store.

| Publisher database result | PASS | BLOCK | HOLD |
|---|---:|---:|---:|
| Match | 95 | 0 | 4 |
| Mismatch | 0 | 27 | 2 |

- Define a positive as a detected violation. False positives were 0/99 matching trials. False negatives that actually passed were 0/29 mismatches. If HOLD counts as a missed detection, the rate was 2/29 (6.90%).
- False PASS among issued passes was 0/95. Incorrect BLOCK among blocks was 0/27. Inconclusive was 6/128 (4.69%). Counting every HOLD as a release stop, 4/99 matching trials were delayed.
- Detected 27/29 mismatches (93.10%). **17 of 27 were reason differences**. Nine had a refund shortfall alone. One had an unexpected cancellation and two shortfalls. This cannot establish independent duplicate, currency, authorization, destination, reversal or provider error detection rates.
- Same-input repeatability was 128/128. Integration was 128/128 selected trials. [HTTP verification](retail-http.json) imported 176 projected orders using four concurrent clients, retried each and reopened 176/176 after restoring a backup. The financial-only API issued **159 PASS, 11 BLOCK and 6 HOLD** on orders. The task-level checker also considers cancellation reasons and extra cancellations. These are different denominators.
- Internal policy coverage includes caps, minimums, prior balance, approval, eligibility, windows, partial/split restrictions, transaction, order, destination, currency, minimum trials and latency. The tests exercise duplicate, shortfall, misrouting, missing linkage, conflict, outage, timeout, reversal and cancellation. Independent coverage is restricted to pending order cancellation, full repayment, agreement on original payment method and reason. There is no measured coverage fraction for a merchant's complete business policy.
- [Separate exchange and return analysis](order-comparison.json) on the same 1,824 trials found 576 in scope, with 433 matching passes, 51 mismatch blocks, 15 matching blocks, 77 holds and 1,248 excluded. All 15 disagreements concern task 58. The strict checker compares original-item and replacement pairs. It blocks some exchanges the publisher accepts. Against that label, incorrect BLOCK is 15/66 (22.73%), false positive 15/481 (3.12%) and inconclusive 77/576 (13.37%). Preserve this stricter pairing check until a merchant specifies its policy. Never combine this matrix with the cancellation result.

## Reproduction

From the extracted project run these commands. Browser tests need Node 22+ and Edge on Windows or CHROME_PATH pointing to Chrome. The full external comparison needs Git, a separate clean source checkout with original LF bytes and sufficient space. Use fresh output directories. The commands that regenerate browser and HTTP receipts replace those specific local test artifacts.

```sh
python -m unittest -q
node --test test-*.cjs
python verify-quality.py
node verify-workspace.cjs
git clone --no-checkout --filter=blob:none https://github.com/sierra-research/tau2-bench.git ../tau2-source
git -C ../tau2-source -c core.autocrlf=false restore --source=d92229001ad574251e4696545abcae1e74c3edaf --worktree -- data/tau2/domains/retail/db.json data/tau2/results/final
python validate_external.py ../tau2-source --output external-check.json --cases ../retail-cases
python verify-retail.py ../retail-cases --output http-check.json
node validate-orders.cjs ../tau2-source
```

The original Windows full checkout encountered unsupported paths. Only the pinned blobs needed for scoring were read. The repeated external report was byte-identical locally, SHA-256 bf963c7cfd09b60b902460214f3314df8688a9f571c784d82a1d0cd3602e236f. Different line endings can change the file digest. Hosted CI uses committed captures and synthetic tests, without fetching the external corpus or generating new model output.

## Execution, performance and cost

- 41 Python and 14 JavaScript tests passed. The Python suite includes 400 seeded amount invariants. [CLI outcomes](studio-cli.json) were 1 for the failing retry, 0 for stable and 2 for cancellation. [Browser evidence](PRODUCT-BROWSER.json) includes a custom 143.27 scenario, import, comparison, audit, monitor and 375/768/1440 pixel screenshots. Edge navigation occasionally timed out on this Windows machine. Clean reruns and the hosted Chrome run passed.
- [HTTP evidence](QUALITY-HTTP.json) records 40 local sequential Studio reference requests, median 60.88 ms and nearest-rank p95 78.01 ms on Python 3.14.2 development server. Four-client order imports had median 64.16 ms and max 291.82 ms. The older 5,000-event v1 import median was 178.43 ms in the December 9 record and 329.76 ms in this run. These were uncontrolled runs. The current sample is slower. [Historical queue benchmark](queue-benchmark.json) measured a median indexed query of 0.0033 ms against 0.5227 ms for a scan. These measurements do not establish cloud throughput.
- [Migration](migration.json) used the old implementation to store a v1 review, backed it up, initialized the new schema twice, compared all old columns, then reopened the backup with the old service. An initial test helper left a Windows file handle open during cleanup. A repeat with explicit close passed, including cleanup. [Rollback guide](../ASSURANCE.md).
- Twelve actual local Qwen decisions used 4,599 reported tokens, averaging 383.25 per execution. Raw + fresh, bounded + fresh, bounded + stable and USD 65.39 without approval each ran three times. Their respective median end-to-end durations were 3.647, 1.030, 1.037 and 1.160 seconds. Warm-up and disk journaling vary. Four captured groups were rechecked after HTTP import and service restart. Zero metered model requests were made in this experiment. Local electricity, hardware, engineering time and production hosting remain unmeasured.
- **Planning scenario only.** At an assumed USD 20 monthly compute and storage budget and 10,000 deterministic executions, fixed allocation is USD 0.002 per execution before support, backup, network and model charges. At 1,000 executions it is USD 0.02. Actual per-test cost needs measured usage and provider bills. A simulated overpayment cannot be counted as savings.

## Commercial assessment

The likely buyer is a retail engineering team with a support agent already able to initiate refunds. A developer must map real order, receipt, operation and destination IDs, supply eligibility and approval facts and define a finality window. Integration time for an unfamiliar engineer remains unmeasured. The hard part is obtaining trusted reconciled data and organizational permission. A team with one payment service and good tests may prefer keeping its own assertions.

| Alternative | What it does well | Decision for ReplayDesk |
|---|---|---|
| [Stripe idempotency keys](https://docs.stripe.com/api/idempotent_requests) | Prevent repeat execution of supported keyed requests at the provider. | Keep provider controls. Evaluate resulting receipts against obligations, including operations submitted with different keys. |
| [LangSmith](https://docs.langchain.com/langsmith/evaluation-types) and [Langfuse](https://langfuse.com/docs/evaluation/overview) | Broader trace collection, evaluation workflows, experiments and integrations. | Offer a small deterministic financial check alongside a team's existing observability. No head-to-head speed or reliability benchmark was performed. |
| [Braintrust](https://www.braintrust.dev/pricing) | Team-oriented experiments and observability with a free tier and paid service. Its public Pro listing showed USD 249/month when checked. | A team can implement comparable checks there. The hypothesis is reduced custom work from a refund-specific contract and timeline. |
| [Sierra τ²-bench](https://github.com/sierra-research/tau2-bench) | Independent simulated environments, user behavior and database-grounded labels. | Use its evidence for validation. ReplayDesk adds receipt-focused review and private operational history. |
| [Ollama structured output](https://docs.ollama.com/capabilities/structured-outputs) | Local schema-constrained inference. | Restrict the decision, compute amounts separately and verify the resulting movement. |

A free local checker and a paid hosted team workspace are hypotheses. Test willingness to pay against self-built checks in a supervised pilot. Record time to first import, agreement with a human reviewer, false stops, support minutes and actual cost. No customers, supported price, market share or return on investment have been established. The previous [five-winner analysis](WINNER-COMPARISON.md) used another competition and cannot predict Infriqa judging.

## Final review and prioritized backlog

1. **Architecture.** Shared pure financial evaluator and a bounded private store. P0 before production — establish a trusted policy and receipt source independent of the client. Multiple teams or replicas require new isolation and storage design.
2. **Correctness and security.** P0 — obtain independently labelled duplicate, reversal and misdirection cases, verify provider finality and prevent untrusted policy substitution. Imported JSON and self-reported actor labels cannot prove identity. Use trusted inputs only. Missing pieces include independent penetration testing, enterprise isolation, immutable external logs and rate controls for private read paths. The CLI executes trusted callbacks directly.
3. **Usability.** P1 — give an unfamiliar engineer the ZIP and a test agent with no coaching. Require them to install, map a ledger, edit a policy, diagnose a failed retry, correct it, rerun and export. Record where they stop. Automated browser coverage is the present evidence.
4. **Differentiation.** P1 — validate merchant-specific partial and split semantics, cross-session ID mapping and operating cost with a design partner. P2 — signed read-only provider integration, managed alerts and richer test generation after the pilot.
5. **Operations.** P0 for the challenge — recover the Infriqa source, set real managed secrets and verify a persistent /data mount, environment isolation, hosted smoke tests and restarts. The hosted GitHub staging container is ephemeral.
6. **Submission.** P1 — get eligibility confirmation, capture the actual cloud workflow and publish the final video URL. See [submission status](SUBMISSION.md). P3 — billing, SSO, customer-specific retention and commercial service targets depend on demand.
7. **Independent review.** Published outcomes and GitHub-hosted automation challenged the implementation. The prior CodeRabbit review applied to the older release only. No independent person has reviewed the new build or completed the workflow. No claim of full business coverage or readiness for live financial decisions is justified.

### Provisional judging

The previous 70/100 in [PRODUCT-REVIEW.md](PRODUCT-REVIEW.md) used two-point gates. Its weights and deductions are retained. The old 5.8 was a handling assessment. These are author estimates, not an official result.

| Dimension | Previous | Current | Evidence and deduction |
|---|---:|---:|---|
| Design 25% | 8 | 8 | Versioned evidence, explicit contracts, measured capacity, architecture. Deduct 2 for unverified production topology. |
| Build 30% | 8 | 8 | Adjustable UI, real local inference, independent recorded agents, CI and HTTP. Deduct 2 for absence of a live independently operated retail-agent integration. |
| Operate 30% | 6 | 6 | Authenticated monitoring, incident resolution and restore checks. Deduct 2 for missing persistent Infriqa deployment and 2 for missing production latency and cost. |
| Value 10% | 4 | 4 | A concrete financial failure with external evidence. Deduct 2 each for narrow independent policy coverage, absent independent user validation and unproven commercial advantage. |
| Demo 5% | 8 | 8 | Working browser workflow, readable decisions, mobile verification and captioned walkthrough. Deduct 2 for missing Infriqa operations recording. |
| Weighted total | 70 | 70 | The product improved inside several gates. None of the remaining two-point conditions has been established. |

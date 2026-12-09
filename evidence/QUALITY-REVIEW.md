# ReplayDesk quality review

Reviewed on December 9, 2026. The reviewed work is in the local preview-path-fix checkout. Publication and Infriqa production verification remain open.

## Verified baseline

QUALITY-BASELINE.json records the local and remote revisions before this review. All 10 Python and 7 JavaScript tests passed. The public browser demo reproduced the faulty refund, its correction, and the ten-trial batch. Infriqa showed Not deployed, no endpoint, and readiness 45 percent with optional model settings inferred as required. The prior 5.8/10 was an assessment of assistance quality. It has no documented category rubric and cannot serve as a measured project baseline.

Three failures were reproduced despite passing tests. Rebuilding the standalone page left five external assets. A provider exception after two settlements changed a proven overpayment into HOLD with no checks. The health endpoint returned HTTP 200 with no worker. The baseline preserves those observations.

## Decisions challenged and corrected

| Area | Alternative considered | Decision and implemented correction | Verification |
|---|---|---|---|
| Managed preview | Root URLs or relative routes | Retain relative asset/API paths so the app can run under a proxy prefix. Correct the generator to inline the revised paths. | Asset existence, prefix resolution, isolated standalone rebuild |
| Partial evidence | Hold every interrupted run or preserve irreversible violations | Preserve BLOCK for settled excess and prohibited refunds. Incomplete acceptable settlement remains HOLD. | Injected failures after settlement and incomplete-control tests |
| Worker errors | Wait for the four-minute lease or expose a handled failure immediately | Record interrupted state, end time and sanitized audit event immediately on an exception. Keep lease recovery for a killed process. | Failed job followed by successful job, old lease recovery tests |
| Readiness | Database ping alone or schema plus worker progress | Check the queue and require worker progress within 240 seconds. Return 503 for unhealthy state. | Missing worker, stale worker and missing schema tests |
| Browser errors | Raw JSON parser errors or actionable service status | Bound requests to 15 seconds, detect HTML responses, show service unavailable, support report hash navigation. | Route-error unit test. Updated live UI browser verification remains open |
| Architecture | PostgreSQL and separate workers or one process and SQLite | Retain one instance and a persistent local volume for this bounded workload. Horizontal scaling needs a separate queue/storage design. | Concurrent requests and restart checks. Production volume still unverified |
| Product positioning | Broad observability suite or focused retail checks | Retain field-level order checks and monetary invariants. Broad integrations would add scope before the shipping gaps are closed. | Published trace decisions and fixture parity |

## Executed verification

QUALITY-TESTS.txt contains 16 passing Python tests and 11 passing JavaScript tests. One JavaScript test compares 60 combinations across the browser simulation and Python engine. Existing archived-record tests still report 3 PASS, 2 BLOCK, 3 HOLD and 2 SKIP.

QUALITY-HTTP.json records the successful Waitress 3.0.2 run on Python 3.14.2 and actual local HTTP results, reference and candidate totals, report download equality, asset hashes, security responses, concurrent request deduplication and report survival across a process restart. Sixteen concurrent retries created one job. The receipt records measured latency for this run. This is a current measurement with no claimed before/after speed improvement. All input and ledgers are synthetic. There were no paid model calls.

The security checks cover wrong media type, malformed JSON, body limits, disabled live-mode authorization, invalid keys, missing resources, CSP and MIME protections. This scope falls short of a penetration test. Report URLs act as bearer links and contain synthetic requests. Multi-user authorization and retention policies need work before accepting private customer records.

## Competitive review

Langfuse provides production tracing, datasets, experiment comparisons, code evaluators, human review and CI regression gates. Its breadth and production feedback loop exceed this project. ReplayDesk offers an immediately runnable, local retail record check with no model judge cost. This is a narrow usability advantage that still needs independent user validation. [Langfuse documentation](https://langfuse.com/docs/evaluation/overview)

Braintrust provides stored experiments, scores and CI threshold policies. It supports substantially broader evaluation workflows. ReplayDesk makes exact receipt and order-field violations visible in a small workflow. Evaluation and CI gating are established features in this market. [Braintrust pipeline guide](https://www.braintrust.dev/articles/llm-eval-pipeline-github-actions)

LangSmith describes final-response, single-step and trajectory evaluation. ReplayDesk adds its particular deterministic store-state policy and failure simulation to that established problem space. Claims of unique agent evaluation technology would be unsupported. [LangSmith evaluation approaches](https://docs.langchain.com/langsmith/evaluation-approaches)

The upstream tau2 benchmark has broader domains and evaluation infrastructure. ReplayDesk imports a limited retail subset and renders an independently computed decision. Its small archived sample establishes reproducibility only. Throughput, coverage and operating cost have not been benchmarked head-to-head against these products. [tau2 repository](https://github.com/sierra-research/tau2-bench)

WINNER-COMPARISON.md identifies five Google ADK hackathon winners and their workflow lessons. The official announcement and project pages were retrieved again. Public descriptions establish the awarded projects and demonstrated use cases. They provide insufficient evidence to reproduce every function, infer private judging scores or establish their internship outcomes. Their workflow lessons are inferences. [Official winners](https://cloud.google.com/blog/products/ai-machine-learning/adk-hackathon-results-winners-and-highlights)

## Seven review rounds

1. Architecture and code review retained the bounded single-instance topology and corrected the packaging dependency.
2. Functionality, reliability and security review corrected partial-evidence loss, worker exception handling and false-positive health. Regression and HTTP checks passed.
3. UX review verified the existing public refund and batch flows. Service errors and navigation were improved. The in-app browser could not reach the local HTTP server, so new visual verification is pending.
4. Competitive review narrowed the advantage claim to deterministic retail checks and a low-friction browser workflow. Independent adoption evidence is missing.
5. Infriqa review confirmed the application remains undeployed. Optional credentials are inferred as required and the earlier hosting upgrade issue has no verified resolution. Ticket tkt-0c9a3a71a87a was submitted earlier. Current support resolution is unverified.
6. Submission review assembled the factual overview and evidence inventory in SUBMISSION.md. Eligibility after the December 8 milestone, a current hosted deployment and a final cloud walkthrough remain unresolved.
7. Independent review found the generator regression, then stopped at the reviewer usage limit. Its report is partial. Final scoring below is a provisional author review.

## Provisional scoring

Each category uses five two-point checks. A check receives two points only when its evidence is present. Baseline scores below are reconstructed from the verified starting condition. They are separate from the earlier handling score. Official weights are applied to each score divided by ten.

| Category | Baseline | Current | Earned evidence | Every remaining deduction |
|---|---|---|---|---|
| Design, 25 percent | 6/10 | 6/10 | Clear problem, documented topology, explicit tradeoffs | 2 for unverified production topology alignment, 2 for missing capacity validation |
| Build, 30 percent | 6/10 | 8/10 | Working core, public demo, reproducible automated checks, corrected failure-path coverage | 2 for no credentialed end-to-end live-model trial |
| Operate, 30 percent | 4/10 | 6/10 | Diagnostics, restart/recovery evidence, failure-aware health checks | 2 for no verified persistent Infriqa service, 2 for absent production latency/cost evidence |
| Value and originality, 10 percent | 4/10 | 4/10 | Concrete retail failure and reproducible external example | 2 for no independent user validation, 2 for narrow corpus/coverage, 2 for unproven competitive advantage |
| Demo, 5 percent | 6/10 | 6/10 | Interactive public flow, plain-language outcome, existing walkthrough | 2 for missing final Infriqa operations video, 2 for updated first-time/mobile usability verification |
| Weighted total | 52/100 | 64/100 | Local candidate quality | Remote main still contains the prior version |

The original totals of 53 and 65 were arithmetic errors. The category weights produce 52 and 64.

These scores assess the local candidate using the explicit rubric. An external judge can disagree with the rubric or deductions. Submission readiness remains blocked regardless of the total. A defensible 10/10 requires the missing deployment, live integration, operational, independent-user and final demonstration evidence.

## Access and publication limits

Git fetch succeeded. The native credential helper supplied no usable GitHub credential. Browser upload failed with a lost connection and confirmed no commit. The GitHub plugin connection has not been confirmed. Browser access later returned, but localhost timed out and the file-upload route remains unverified. No paid hosting upgrade was authorized or purchased. The current local improvements must be published and their CI verified before claiming GitHub synchronization.

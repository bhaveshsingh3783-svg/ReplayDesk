# ReplayDesk

**15 December update** — Refund Studio now credits payments that reached the correct customer even when a duplicate or prohibited split blocks the release. The new regression also checks misdirected payments.

ReplayDesk checks whether a retail agent fulfilled a refund obligation. An agent can say it processed the refund even if the customer received nothing, or a retry paid twice. Refund Studio evaluates receipts against an editable policy, records the result and lets you compare a corrected agent.

## Start Refund Studio

Extract the archive and double-click **Start-ReplayDesk.cmd** on Windows or run **python launch.py** with Python 3.10+. Visit http://127.0.0.1:8765/studio. Choose **Load example**, change the amounts, then select **Run reference test**. Pin the result and switch the retry key to **Reuse the same key** to test the correction.

[Run your agent and define policies](ASSURANCE.md) | [65-second walkthrough](evidence/Refund-Studio.mp4) | [Evidence and limits](evidence/VALIDATION.md) | [Submission status](evidence/SUBMISSION.md)

**Pilot scope** - One private team, synthetic or minimized ledger data, deterministic reference execution, optional local Qwen and externally supplied receipts. No live payment connection. The previous revision passed [hosted checks on the review branch](https://github.com/bhaveshsingh3783-svg/ReplayDesk/actions/runs/49287428500). Infriqa hosting is pending.

## Legacy refund workspace

Open http://127.0.0.1:8765/workspace and choose **Load a labeled sample** for the previous import workflow. Its legacy checks cover duplicate and capped payments. Use Studio for required amounts and destinations.

For your own executions, choose **Choose refund JSON**. The input contract and integration example are in [PRODUCT-GUIDE.md](PRODUCT-GUIDE.md). The workspace stores normalized ledger fields in `data/replaydesk.db`. Hosted installations require `REPLAY_WORKSPACE_TOKEN` and HTTPS. Local operation and deterministic review need no model API key.

```sh
python review-refunds.py examples/refund-run.json --sandbox --output review.json
```

The included synthetic example intentionally exits 1 with BLOCK. PASS exits 0 and HOLD or invalid input exits 2. The gate uses the original evidence even when the sandbox passes. [Current executed checks and remaining launch blockers](evidence/PRODUCT-REVIEW.md)

## Existing public sample lab

The public static lab runs entirely in the browser. The private workspace requires the Python service. The complete refund workspace passed the hosted regression, real-browser and authenticated container-staging pipeline on main at 9039bc5f41a297ece5b0cc023f477a5cebaea5cf. [Hosted verification](https://github.com/bhaveshsingh3783-svg/ReplayDesk/actions/runs/48275863198)


[Open the live demo](https://bhaveshsingh3783-svg.github.io/ReplayDesk/START-HERE.html) · [Watch the walkthrough](evidence/ReplayDesk-Walkthrough.mp4) · [Inspect the passing CI run](https://github.com/bhaveshsingh3783-svg/ReplayDesk/actions/runs/46257456724)

The December 9 baseline review is recorded in [QUALITY-REVIEW.md](evidence/QUALITY-REVIEW.md), with product improvements and hosted verification in [PRODUCT-REVIEW.md](evidence/PRODUCT-REVIEW.md). Reproduce the isolated HTTP, concurrency and restart checks with `python verify-quality.py`.

## Try it in one minute

Open the live demo above, or download `START-HERE.html` and open it in your browser. No installation, account or API key is needed. Choose **Inspect the exchange**. In this published GPT-4o mini trial, the task specified a full-size keyboard without backlighting. The simulated store accepted an 80% keyboard with RGB lighting. The thermostat on the same exchange was correct. ReplayDesk blocks the release and displays both records.

Choose **Audit the 10 published trials** to see every trial from a separate run. Select individual trials to inspect expected and observed changes. Choose **Import your own run** to review a tau2 retail results file on your computer. The included `evidence/sample-retail-run.json` works with that control. **Download decision report** saves the decision and supporting records.

Below the review, choose **Test the ₹799 refund**, then **Test the corrected version**. The first candidate settles ₹1,598. The corrected candidate settles ₹799. Change the order amount to test another case.

## Recorded evidence and scope

The auditor joins each recorded assistant action to its store response by call ID. It checks the order, payment method and each original item paired with its replacement. A separate upstream database result is displayed for comparison. The checker computes its own decision. It reviews exactly one expected retail exchange or return per trial. It can identify a requested order change. Refund settlement requires separate ledger evidence.

| Across one ten-trial archive | Result |
|---|---|
| 3 passed | The accepted order change matched on all checked fields. |
| 2 blocked | The store accepted a different change. |
| 3 held | The tool records did not establish a complete, unambiguous acknowledgement. |
| 2 outside scope | These tasks required pending-order changes. |

The featured trial and the batch come from different recorded runs of the same model and benchmark. Task 0 appears in both. These small samples cannot estimate the model's general failure rate. The embedded source records keep tool names, IDs, fields needed for comparisons and relevant product options. They omit conversations, contact details and unrelated store fields. Order and payment identifiers are consistently aliased. All stores here are benchmark or simulated stores.

**Original one-trial record** · [Pinned benchmark export](https://huggingface.co/datasets/foundation-models/eval-runs/blob/c13db40/tau2-bench/gpt-4o-mini/with-patch/agent-lens-retail-gpt4o-mini-direct-tau2-t1-k1/results.json)

**Original ten-trial record** · [Pinned benchmark export](https://huggingface.co/datasets/foundation-models/eval-runs/blob/c13db40/tau2-bench/gpt-4o-mini/with-patch/agent-lens-retail-gpt4o-mini-direct-tau2-t10-k1/results.json)

With Node 22 or later, replay either downloaded results file using `node audit-gate.cjs results.json decision.json`. For the bundled batch run `node audit-gate.cjs --published decision.json`. The exit codes are 0 for pass, 1 for block and 2 for hold or invalid input. A skipped trial holds a batch unless a proven mismatch already blocks it. Rebuild the minimized records with `node rebuild-samples.cjs single-results.json batch-results.json`, then regenerate the standalone browser edition using `python make_offline.py` from this directory. Run `node --test test-*.cjs` to verify import, record matching and gate behavior.

## Run the service

**Run new comparisons on Windows:** extract the entire ZIP, then double-click `Start-ReplayDesk.cmd`. Requires Python 3.10 or later on PATH. The workspace opens at http://127.0.0.1:8765/workspace. Choose Sample lab to follow the comparison steps below. Keep the terminal open while using it. On macOS or Linux run `python3 launch.py`. Local fixture mode uses only the Python standard library.

1. Choose **Delayed confirmation**, candidate **Retry change**, amount **₹799**. Click **Run comparison**.
2. Compare the receipts. Both responses report completion. The reference settled ₹799 once. The candidate issued a second refund after the simulator recorded the first and withheld its acknowledgement.
3. Change the amount and run again. Select **Verified reference** to pass the same case. Select **Ineligible order** with **Policy prompt change** to test a second failure. Select **Provider unavailable** for a deliberate hold.
4. Expand **Tool calls** for the first difference. Download the JSON or copy the report permalink. Permalinks resolve on the same deployment while its persistent database exists. History is local to the browser.

## Architecture

```mermaid
flowchart TD
    T["Recorded retail trials"] --> C["Order evidence checker"]
    C --> J["Browser report or CI exit code"]
    UI["Browser and release client"] --> API["Python web service"]
    API --> DB["SQLite jobs, audit and reports"]
    DB --> W["Leased replay worker"]
    W --> A["Reference store and agent"]
    W --> B["Candidate store and agent"]
    A --> M["Optional OpenAI endpoint"]
    B --> M
    A --> E["Read-only ledger checks"]
    B --> E
    E --> DB
```

The two stores are isolated in memory per trial. Inputs, starting-state hashes, tool events, prompts' hashes, customer response, usage and final receipt lists are captured in the durable report. An interrupted attempt starts a clean trial. An expired lease is reclaimed after 240 seconds and one additional attempt is allowed. The audit records the interruption; individual tool events of a killed attempt may be lost before report commit. Request keys deduplicate accepted POSTs. Within each store a stable refund key deduplicates retry effects for the fixed adapter. A case-level PASS covers that comparison. The CLI release gate evaluates the full suite.

**Topology decision:** a single application instance with one worker and SQLite on a persistent volume makes the first build runnable without a database service. SQLite WAL requires suitable local filesystem semantics. Keep one instance and mount durable storage. A shared PostgreSQL queue and independently scaled workers are a later migration. The Docker image runs Waitress and uses a non-root account.

## Agent modes

| Mode | What executes | What it establishes |
|---|---|---|
| Deterministic fixture | Explicit reference and candidate policies call the simulated tools. | Repeatable evaluation of ledger rules, delivery failures and release decisions. Customer wording is fixed for these runs. |
| Live model | The same model endpoint chooses lookup, refund, status and finish calls. The policy candidate changes the system instructions. | Actual model behavior under the entered wording, measured per fresh run. A model may avoid the seeded mistake. |
| Saved evidence | Stored reports rendered without calling a model. | What happened in that named comparison. |

For live mode set `OPENAI_API_KEY`, `REPLAY_OPERATOR_TOKEN` (a private high-entropy operator credential), and optionally `REPLAY_MODEL` in the server environment before starting. Use HTTPS for a hosted instance. Enter the operator token only in the live-mode control. The default model is `gpt-4o-mini`. Set an accessible model snapshot for a pinned evaluation. Only synthetic customer messages belong here. Live runs send those messages to the provider and include them in the report.

The web queue permits ten accepted live pairs per UTC day by default (`REPLAY_DAILY_MODEL_PAIRS`), with at most seven tool decisions per side per attempt. Recovered attempts may repeat calls. Usage includes attempted calls and provider-reported tokens for completed responses. Set the provider spending limit separately. Estimate cost by multiplying prompt and completion tokens by the rates for the model snapshot and pricing date. Real token costs, prompt-only regression rates and provider latency still require a credentialed live trial. CLI evaluations run under operator control outside the web quota.

## Quality gate and operations

```sh
python -m unittest -v
python gate.py --candidate retry --output blocked.json
python gate.py --candidate fixed --output passed.json
python diagnostics.py
```

The retry command intentionally exits **1**. Fixed exits **0** on fixture success. Missing model credentials in live mode yield **2**. A failing candidate blocks. A missing or unsuccessful reference holds the comparison unless the candidate already has a proven violation. Using `--mode model --repeats 5` runs twenty pairs and can incur charges.

The included GitHub Actions workflow tests the repository and uploads the gate report even on failure. Only a passing gate reaches the job that builds the image, starts an ephemeral staging container, checks its commit through `/version` and runs a blocked and a corrected fixture through its HTTP interface. Manual dispatch can select the intentionally faulty release. Select live mode and use the repository secret for model evidence. For persistent Infriqa promotion, use a reviewed passing commit and the provider's deployment approval flow. Hosted CI completed both jobs. The staging receipt records the original order totals and the checks after a container restart. Persistent Infriqa deployment is pending.

**Operational diagnostics.** GET `/api/metrics` returns queue state, oldest queued time and verdict counts. GET `/health` checks the queue schema and worker progress, returning HTTP 503 when unavailable. GET `/version` exposes the build identifier. Each report carries attempt history, timestamps, model calls, tokens and side latency. If jobs queue up, inspect the oldest run and check the worker lease; a hard interruption can require four minutes before recovery. Review HOLD reports before promotion. A synthetic outage holds without charging the provider. A proven excess refund or policy violation remains BLOCK when a later provider error interrupts the trial. Worker exceptions immediately mark the job interrupted and keep subsequent jobs available.

**Local evidence.** `evidence/summary.json` summarizes 60 deterministic fixture comparisons. The reference candidate passed 20/20. The retry change was blocked in 10/20, and the relaxed policy candidate in 5/20. These are controlled-case counts. The recovery JSON records a deliberately expired lease and successful second attempt. The queue benchmark compares the same SQL lookup with and without the (state, created) index against 12,020 synthetic history rows. It retains query plans and 60 alternating samples per strategy. These timings measure local queue selection only. Raw suites include true/false customer outcome and receipt checks.

## Infriqa deployment handoff

1. Use a public repository containing the extracted project at its root, including the hidden `.github/workflows` directory. Keep the database and secrets outside Git.
2. Connect that repository to Infriqa and review the inferred architecture against the diagram. Choose one container, port 8765 (or the platform-provided PORT), and a persistent writable volume at /data for UID 10001. Supply build commit as BUILD_SHA and REPLAY_WORKSPACE_TOKEN through secret configuration. Model settings are optional for the refund workspace and fixture lab. If the selected hosting option has ephemeral storage only, arrange persistent storage before claiming durable operation.
3. Build the Dockerfile, approve deployment and check the public /health and /version. Run `python verify-deployment.py https://YOUR-HOST --output infriqa-receipt.json` against your service. It sends two fixture jobs, repeats each idempotency key and saves the observed release decisions and queue metrics. Run a fresh judge comparison, restart once and reopen its permalink. Keep the previous passing image digest for rollback. Once restored, rerun eligible and delayed controls.
4. Capture the actual Infriqa topology, public URL, CI failure and recovery, deployment identifier, and measured live before/after evidence. Record the final Design → Build → Operate video on the deployed instance. Submit the repository, diagrams, evidence, video and URL on Unstop.

**Judge's boundary for this build:** the browser demo is publicly accessible and the hosted container passed HTTP and restart checks. The model adapter has a mocked protocol test. Persistent Infriqa operation, provider billing and a fresh credentialed model trial remain unverified.

## Design references

The opening screen applies the landing-page-design workflow from AI Design Skills: one working primary action, a receipt beside the claim, embedded Geist typography, explicit spacing and corner radii, and reduced-motion support. The operator workspace uses direct explanations for business outcomes and store actions. Design guidance from [Unslop by Damir Sokolovsky](https://github.com/heydamir/unslop) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) and [AI Design Skills by elayadesign](https://github.com/elayadesign/ai-design-skills) informed the layout, visual hierarchy and primary action.

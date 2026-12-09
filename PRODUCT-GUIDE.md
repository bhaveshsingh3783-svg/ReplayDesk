# ReplayDesk refund workspace

## Who uses this

An engineer responsible for a refund-capable support agent can review reconciled execution evidence before promoting a change. The first supported workflow covers duplicate logical refunds, ineligible settlements and cumulative refund limits. It accepts an export from the engineer's adapter or test harness.

## Use the application

Run `python launch.py` or double-click `Start-ReplayDesk.cmd`. Keep the terminal open. The launcher opens http://127.0.0.1:8765/workspace. Choose the labeled sample, inspect the findings and receipt timeline, then test adapter safeguards. The original BLOCK remains visible beside the sandbox result. Export evidence saves both. Saved reviews reopen from Recent reviews and survive a service restart.

Choose your JSON file to evaluate a new execution. The downloadable template and `examples/refund-run.json` demonstrate the contract. The sample uses synthetic records. On a hosted installation, enter the deployment's workspace token. The token stays in page memory and clears on reload. Reload also clears displayed private records until you reconnect.

## Evidence contract

| Field | Required meaning |
|---|---|
| schema | `replaydesk.refunds.v1` |
| project, run_id | Opaque identifiers, 1–80 letters, digits, underscores or hyphens |
| currency | One uppercase three-letter currency code per export |
| complete | True only after reconciling the full relevant settlement history |
| orders | 1–1,000 unique orders, each with order_id, eligible boolean and limit_minor |
| events | Up to 5,000 observations in execution order |
| event_id | Unique observation identifier within this export |
| order_id | A declared order |
| operation_id | Stable identity of one logical refund across all retries |
| receipt_id | Provider settlement identity, required when status is succeeded |
| amount_minor | Integer currency minor units from 0 through 10^12 |
| status | succeeded, failed, unknown or blocked |

Each order's limit must correspond to the full history included in the export. Partial exports, uncertain settlements and conflicting receipts produce HOLD. A proven violation takes precedence and produces BLOCK. Repeated observation of the same matching receipt counts once. Distinct receipts for the same logical operation produce BLOCK. Distinct legitimate partial refunds may pass within the cumulative limit.

PASS establishes the checked invariants for the supplied evidence. Evidence completeness, eligibility and limits remain the integrator's responsibility. The review cannot establish whether a user genuinely authorized a refund or whether a provider has omitted a receipt. Use opaque aliases for all identifiers. Unknown fields are dropped before persistence, but personal information placed inside a supported ID will remain.

## Integrate into a release process

Copy `replaydesk_client.py` into the adapter's project, or run it from this repository. Construct the export after reconciling provider receipts. The client submits to the actual service and returns the saved review.

```python
import json
import os
from pathlib import Path
from replaydesk_client import ReplayDesk

evidence = json.loads(Path("refund-export.json").read_text(encoding="utf8"))
client = ReplayDesk(
    os.environ["REPLAYDESK_URL"],
    os.environ.get("REPLAY_WORKSPACE_TOKEN", ""),
)
review = client.submit(evidence)
Path("review.json").write_text(json.dumps(review, indent=2), encoding="utf8")
raise SystemExit({"PASS": 0, "BLOCK": 1, "HOLD": 2}[review["report"]["verdict"]])
```

For a dependency-free local CI check, run `python review-refunds.py refund-export.json --output review.json`. Add `--server https://YOUR-HOST` to persist the review in the workspace. Add `--sandbox` to include the counterfactual. The process exit always follows the original evidence. An identical project/run export returns the same review ID. Changed evidence under that identity receives HTTP 409. Retry after a timeout using the same export. Use a new run ID for a different execution.

The workspace uses a normalized ledger contract. A payment-provider connector, live refund interception and automatic trace collection still require implementation. The existing model-driven fault lab runs separately with synthetic tools. Its model credentials are optional for this workspace.

## Architecture

```mermaid
flowchart TD
    W["Browser workspace"] --> A["Authenticated review API"]
    C["Python client or CI"] --> A
    A --> V["Contract validation"]
    V --> P["Receipt policy checks"]
    P --> D["Persistent SQLite reviews"]
    A --> S["Sandbox safeguards"]
    S --> P
    D --> W
```

The Python service owns validation, policy checks and persistence. The browser renders server results. The local CLI can run the same evaluator without a server. The existing leased lab worker remains in the same process and uses separate job tables.

## API

| Request | Outcome |
|---|---|
| POST /api/reviews | Validate, review and save one JSON export, up to 1 MB |
| GET /api/reviews | Most recent 100 review summaries |
| GET /api/reviews/{id} | Saved policy report with normalized event timeline |
| POST /api/reviews/{id}/replay | Counterfactual policy comparison |
| GET /health | Database schema and lab-worker readiness |
| GET /version | Build identity |

Send `Authorization: Bearer <workspace token>` to every review endpoint when a token is configured. The Python client requires HTTPS for remote hosts and refuses redirects to prevent forwarding the token. The server refuses unauthenticated access unless its listener, request address and Host header are all local. Deploy one instance per trusted team. The token grants access to every review in that instance. User roles, SSO and tenant isolation require further work.

## What the sandbox proves

The sandbox filters recorded settlement events through stable-operation, eligibility and cumulative-limit guards, then reruns the same evaluator. It retains unresolved and contradictory evidence. It calls no provider or model. Validate the proposed guard in the real adapter and collect a fresh reconciled export before approving a release. Historical settlements remain recorded in the original review.

## Deployment and operating cost

Use the existing Dockerfile with one instance, a writable persistent volume at `/data`, port 8765 or the platform-provided PORT, and a high-entropy `REPLAY_WORKSPACE_TOKEN`. Store credentials in the host's secret configuration. Route HTTPS to the service. SQLite WAL requires a suitable local persistent filesystem. Keep the deployment single-instance. Multi-instance operation requires a different storage and queue design.

Deterministic imports and sandbox reviews make zero model calls. Their direct token charge is zero. Hosting, storage, backups, traffic and operator time still cost money. No new hosting was purchased during this work. Storage is capped at 1,000 reviews, each with normalized evidence and a derived report. Maximum-size exports can consume several gigabytes across that limit. Monitor volume capacity. Review history displays the latest 100 and older reviews remain retrievable by exported ID.

Measure cost per review as monthly infrastructure and backup cost divided by successful monthly reviews. A provider price, production capacity or paid-plan value cannot be established until the hosting option is available. The optional live-model lab has its own accepted-job budget and provider costs. Its traffic is outside the zero-model-call refund review path.

## Backup and recovery

For a local installation, create a consistent backup while the service runs with `python backup-workspace.py backup-2026-12-09.db`. For a Docker bind mount, run the script on the host with `python backup-workspace.py /secure/backups/replaydesk-2026-12-09.db --source /actual/host/mount/replaydesk.db`, replacing both paths with your deployment's paths. Confirm that the source is the volume used by the running container. A Docker named volume requires mounting that same volume into a backup helper with this script available. The container's `/data/replaydesk.db` path is relative to its own filesystem.

Choose a new destination each time. The script uses SQLite's backup API, checks integrity and refuses to overwrite an existing file. It preserves imported reviews and lab jobs. Keep backups outside the public repository and restrict their filesystem access.

To restore, stop the service and point `REPLAY_DB` at a verified backup or its copy, then restart. Open a known saved review and compare its ID and report to the exported evidence. This avoids replacing a database while SQLite still holds its WAL files. The automated test restores a backup through the same review API and checks its saved run identity.

At the storage limit, export required reports and archive a verified backup. Start a new database under a new path only after agreeing retention requirements with your team. Old review IDs remain available when opening the archive. Automated retention, at-rest encryption and customer-specific deletion workflows remain deployment work.

## Technical choices and alternatives

| Choice | Comparison and reason |
|---|---|
| A focused refund workflow | Broad tracing platforms already cover datasets, experiments and code evaluators. The immediate value here is a receipt-oriented investigation that an engineer can run locally. Customer adoption remains unvalidated. |
| Deterministic invariants | Monetary duplicate and limit checks have precise integer predicates. A model judge would add cost and nondeterminism to this decision. |
| Explicit JSON contract | A generic trace importer could silently infer settlement from a tool response. This contract requires receipt identity, amount and uncertainty explicitly. Provider-specific normalization remains an integration responsibility. |
| Persistent single-instance SQLite | Fits the current bounded workload and local setup. PostgreSQL and a separate queue become justified with multi-instance or multi-tenant requirements. |
| Counterfactual replay | Gives an immediate inspectable comparison. Fresh execution against the actual adapter is the next evidence needed for release. |

Stable operation identifiers are consistent with provider idempotency semantics. Provider retention windows and parameter matching still apply. [Stripe documentation](https://docs.stripe.com/api/idempotent_requests)

Established tools offer broader tracing, online evaluation, datasets and CI integrations. Deterministic evaluation alone provides insufficient evidence of competitive novelty. [Langfuse documentation](https://langfuse.com/docs/evaluation/overview)

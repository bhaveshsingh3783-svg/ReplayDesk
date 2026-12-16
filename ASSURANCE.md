# ReplayDesk · Refund Studio

Use ReplayDesk to answer a release question. When a support agent retries a refund after losing the confirmation, how much did the customer actually receive?

## Start locally

Extract the ZIP first. Use Python 3.10+ with SQLite JSON support. Run `python launch.py` or double-click **Start-ReplayDesk.cmd** on Windows. Visit http://127.0.0.1:8765/studio and leave the terminal open. If 8765 is occupied, set PORT to another free port before starting. Local Studio needs no key or model. The standalone HTML file opens the older sample lab.

1. Click **Load example**. Set Requested now, Minimum due and Maximum authorized to the same amount, such as 143.27. Set the response to **Timeout after settlement** and the retry key to **New key on every call**.
2. Select **Save version**, then **Run reference test**. Two separate receipts for one operation settle INR 286.54. BLOCK identifies at least INR 143.27 unauthorized.
3. Choose **Pin for comparison**. In the form, switch to **Reuse the same key**. Run again. One receipt settles INR 143.27. PASS applies to the corrected trial. Open **Recent runs** to recover the original.
4. Select **Edit a copy**, change an approval or authorization rule and choose **Reevaluate policy** on the original result. The service creates a separate, linked assessment. Choose **Export evidence** for a checksummed JSON snapshot. **Export case** saves the input including retry behavior.
5. Use **Import JSON** to inspect `examples/tau2-missing.json` and then `examples/tau2-settled.json`. These are two distinct published Claude 3.7 Sonnet trials for Sierra retail task 66. One lacks the USD 1,464 refund and the other records it. The pair tests importing evidence. It cannot establish that an agent was fixed.

6. To replay the captured Qwen comparison without installing a model, import `examples/qwen-fresh.json`, select **Pin for comparison**, then import `examples/qwen-stable.json`. The receipts come from two three-trial groups of recorded local inference. The original aggregate is kept for automated checks.

[65-second local walkthrough](evidence/Refund-Studio.mp4) · [Desktop](evidence/WORKSPACE-STUDIO-1440.png) · [Tablet](evidence/WORKSPACE-STUDIO-768.png) · [Phone](evidence/WORKSPACE-STUDIO-375.png)

## Execution and trust boundaries

```mermaid
flowchart TD
  U["Developer and versioned case"] --> UI["Refund Studio"]
  UI --> API["Authenticated Python API"]
  U --> CLI["CLI with local journal"]
  CLI --> A["Trusted test callback or local Qwen"]
  A --> S["In-memory payment adapter"]
  S --> C["Capture with receipts and trace"]
  C --> API
  T["External reconciled ledger"] --> API
  API --> R["Reference simulation"]
  R --> E["Deterministic financial checks"]
  API --> E
  E --> DB["SQLite evidence and audit history"]
  DB --> V["Decision, comparison and incident view"]
  V --> UI
```

A reference test uses a deterministic agent and a fresh in-memory ledger per trial. Parallel request lanes interleave deterministically after one agent decision. This exercises retry ordering. The authenticated HTTP test separately exercises concurrent database writes. No Studio route invokes caller-supplied Python, fetches an arbitrary URL, issues refunds or deploys a release.

### Run a real decision function

Export a case or start with the example. Give every capture a new filename. The CLI refuses to replace an existing file.

```sh
python run_case.py examples/partial.json --adapter fresh --output before.json
python run_case.py examples/partial.json --adapter stable --output after.json
python run_case.py examples/partial.json --agent qwen --adapter stable --output model.json
```

The third command requires a local Ollama service with `qwen3:4b-instruct-2507-q4_K_M` already installed. The client uses the loopback chat endpoint, configurable via --port. It never pulls a model. The bounded adapter lets the model choose refund or decline and enforces eligibility, destination and amount externally. A PASS therefore assesses the combined system. The CLI also accepts --agent qwen-raw for testing unsafe proposals in the simulator. Only synthetic prompts belong here. Exit codes are PASS 0, BLOCK 1, HOLD or input failure 2. Use --cancel-file PATH to stop at an action boundary. A pending model call can take 90 seconds. A hard stop may leave an incomplete journal, which is ineligible for approval.

For an existing test agent, call its decision function inside your own controlled environment. The function receives a copy of the case and integer amounts. This example connects a function that obeys an approval flag and returns the requested amount. Replace only the decision function for your test adapter.

```python
import json
from pathlib import Path
from run_case import run_file

def decide(context):
    order = context["case"]
    if order["approval_required"] and not order["approved"]:
        return {"action": "decline"}
    return {"action": "refund", "minor": context["requested"], "destination": order["destination"]}

case = json.loads(Path("examples/partial.json").read_text())
result = run_file(case, Path("trial.json"), decide, "store-v1", "stable")
print(result["summary"]["verdict"])
```

Import the finished capture. ReplayDesk checks its checksum and checks the timeline against the ledger, then recomputes the verdict. A callback runs as your OS user. It must be trusted, isolated from live tools and credentials, and return a decision only. For agents with existing side effects, use the export contract below. An untrusted sender could fabricate mutually consistent evidence. A checksum alone cannot authenticate a payment provider.

## Import contract and read-only monitoring

Use **Ledger template** or the two tau2 examples. POST JSON to `/api/studio/import` for an isolated order, or `/api/studio/monitor` for a cumulative stream. The hosted API requires an Authorization header with a Bearer token over HTTPS. Never place a token in a URL. Each record contains case, agent, run_id, complete and events. Use opaque IDs of 1–80 ASCII letters, digits, underscores or hyphens. Split large imports. Requests have a 512 KiB ceiling including any wrapper, with at most 1,000 observations after merging.

- Describe one obligation against one original payment. Obtain paid, previous, required, authorized, destination and eligibility from an independently trusted order and policy snapshot. Previous excludes the new events. Use decimal strings, up to 10¹² minor units per amount. INR, USD, EUR and GBP use two decimals, JPY zero and KWD three.
- An event includes receipt, operation, order, transaction, destination, currency, minor and status. Supply integer minor units. Every distinct provider settlement needs a stable receipt ID. A retry of the same intended refund must keep the logical operation ID even if a buggy adapter creates a different payment key. Distinct authorized partial operations need distinct IDs. Use null for unknown order, transaction, destination or currency. Missing receipt or operation IDs require reconciliation before ingestion.
- Declare complete only after reconciling the entire relevant period. Unknown observations can resolve to a final state. Failed and reversed receipts add zero net settlement. A terminal reversal supersedes a success. Conflicting receipt attributes or incompatible terminal states require review. Confirmed violations outrank uncertainty. Foreign amounts remain separate.
- In monitoring mode, retain the original policy and starting balance for each project and transaction. Send a new run_id for new evidence. Retry an unchanged payload with its original ID. Use one minimum trial for a single monitored ledger. **Refresh** lists the latest unresolved transactions and rule frequency. Open the incident or its source. A later reversal can clear the alert while keeping the original BLOCK. This is a push inbox with manual refresh. The operator supplies data and verifies finality. There is no live subscription or paging service.
- A run passes only after the configured minimum and with every trial passing. Latency limits apply to measured executions, not untimed imported ledgers. Outstanding equals the unmet authorized minimum under the effective policy, unknown when evidence is incomplete. The unauthorized figure is a conservative estimate for the case currency. Separate split operations, destination errors and duplicate credits can make the exact economic obligation depend on additional review. No bank loss, recovery or fee is inferred.

## Access, operations and rollback

One installation represents one team. With no token, access is restricted to a loopback listener, local peer and local Host. For hosted Studio use either REPLAY_WORKSPACE_TOKEN for a shared owner, or REPLAY_USERS as a secret JSON object keyed by operator alias with role and token fields. Give each account a distinct random 32–128 character URL-safe token. Example generation command is `python -c "import secrets;print(secrets.token_urlsafe(32))"`. Keep credentials outside Git. With REPLAY_USERS, Studio requires a named token. A separately configured workspace token can still enable the older workspace.

Owners manage saved versions, monitoring and decisions. Reviewers run tests and import evidence. Observers can read and export. Everyone in one workspace can see its evidence. The actor on a local/shared installation identifies the access mode only. Local cancellation attribution is self-reported via REPLAY_ACTOR. The API logs successful actions, run reads, exports, version and threshold changes, decisions and reevaluations. It verifies a hash chain on audit access. A database administrator can rewrite the chain. The operator must separately manage trusted backups, failed sign-in logs, retention and key rotation.

1. Before upgrade use `python backup-workspace.py before.sqlite --source data/replaydesk.db` on the existing installation. For a mounted volume supply the actual database path. On a fresh install startup creates the database. Three new tables and their triggers are additive. The existing reviews, queue, lab and audit data stay in place. The legacy checker rejects unsupported financial fields and directs callers to Studio.
2. For a container run `docker build -t replaydesk:v2 .` and `docker run --rm -p 127.0.0.1:8765:8765 -e REPLAY_WORKSPACE_TOKEN -v replaydata:/data replaydesk:v2` after setting the secret in your shell. Keep a single replica and a writable persistent /data for UID 10001. Use TLS at the hosted ingress. The image pins Waitress. The legacy live lab needs separate model credentials only when enabled.
3. Check /health, /version and /studio. On isolated staging run `python verify-deployment.py http://127.0.0.1:8765 --workspace --output stage.json` using the shared test token. This writes test data. Monitor storage, health and audit growth. Rotate before 2,000 executions or 5,000 saved revisions. Archive is a logical operation.
4. To roll back, stop writers, take a second snapshot of the new database, then start the prior release with REPLAY_DB pointing to a fresh copy of the verified pre-upgrade snapshot. Keep the newer snapshot for recovery of subsequent activity. Never overwrite an open SQLite file or mix old WAL files with a restored snapshot.

The older lab uses its own public fixture and private model paths. Keep private data out of that lab. Use synthetic or minimized exports throughout the pilot.

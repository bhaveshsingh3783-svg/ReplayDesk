# ReplayDesk · submission review

**Verdict on November 29, 2026** · The source and interactive demo are public. GitHub Actions built the container and verified both decisions after a restart. Infriqa produced a repository analysis. Its persistent deployment, cloud measurements and final cloud walkthrough remain outstanding.

| Criterion | Evidence in this delivery | What the jury still cannot verify |
|---|---|---|
| Design · 25% | The architecture diagram shows the service, queue, leased worker and isolated stores. The README also maps the independent recorded-trace checker used by both UI and CI. | Whether the running Infriqa service matches the intended topology and preserves its database across a restart. |
| Build · 30% | A browser reviewer accepts native retail traces. A CLI reproduces browser decisions. Ten Python tests and seven JavaScript tests pass. The GitHub workflow checks the tests, gates the candidate, builds staging and probes two complete jobs. | A fresh credentialed model trial. |
| Operate · 30% | A local query benchmark reduced median job-selection time from 0.523 ms to 0.0033 ms on 12,020 rows. A forced lease expiry recovered on attempt two. The service exposes queue depth, verdicts and waiting time. A deployment probe collects the actual build and decisions. | Production latency, resilience, cost and public accessibility on Infriqa. |
| Practical value and originality · 10% | In an independent published trace, a store accepted a different keyboard. The application identifies the variant mismatch. A ten-trial archive makes holds, exclusions and successes visible. | Use by an independent support or engineering team. The benchmark corpus is small and simulated. |
| Demo · 5% | The offline app, an importable external example and a 48-second walkthrough cover the user journey. A judge can change a refund amount and rerun the fix. | A final video with the deployed Infriqa project, live diagnostics and deployment identifier. |

## Hosted review

A judge can inspect the exchange and run the refund correction directly in the [public browser demo](https://bhaveshsingh3783-svg.github.io/ReplayDesk/START-HERE.html). The full server ran in ephemeral GitHub Actions staging.

The first container run built successfully, then its readiness probe received a connection reset during startup. A bounded retry now waits for a successful version response. The second run verified the expected build, both refund decisions, queue metrics and report persistence across a restart. CI produced two artifacts, `release-evidence` and `staging-receipt`. [Initial failure](https://github.com/bhaveshsingh3783-svg/ReplayDesk/actions/runs/46257208949) · [Passing run](https://github.com/bhaveshsingh3783-svg/ReplayDesk/actions/runs/46257456724)

Infriqa analyzed commit `7a47d0a` and recommended managed Launch with 0.50 vCPU and 1 GB RAM. It identified SQLite and stateful volumes. The scanner inferred a Flask backend and reported no workers. The implementation serves WSGI through Waitress in the container and starts one in-process worker. Keep a single instance and attach durable storage for the SQLite database. The two detected environment variable names enable optional live-model mode. The fixture service runs without them. The public analysis quoted USD 6/month. Account eligibility for hackathon credits and actual billed cost require confirmation.

## What was exercised

- Original publisher records and minimized copies reproduced the same release decisions. The handpicked keyboard trial and the separate ten-trial batch share a task prompt. The judge should use the batch denominator of ten.
- Hosted staging exercised the service over HTTP. The retry candidate settled ₹1,598 and blocked. The corrected candidate settled ₹799 and passed. Each request was submitted twice with the same request key. Both reports retained the same decisions and totals after the container restarted.
- Checked the standalone app in Edge. Opened the external case, selected another trial, requested a downloadable report, imported a valid file, rejected malformed input and exercised the refund correction, custom amount, outage, policy and manual amount controls. At 390 pixels the review fitted the viewport.
- Read `test-results.txt`, `featured-audit.json`, `published-audit.json`, `queue-benchmark.json` and `recovery.json` for the test and operational evidence. `WINNER-COMPARISON.md` lists the five comparable contest winners and the engineering choices informed by their projects.
- The operator can run `python verify-deployment.py https://YOUR-HOST --output infriqa-receipt.json` on their deployed service. It creates two fixture comparisons and records the results. A restart and reopening the recorded run IDs should also be captured for the final video.

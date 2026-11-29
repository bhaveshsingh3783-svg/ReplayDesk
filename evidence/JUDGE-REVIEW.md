# ReplayDesk · submission review

**Verdict on November 29, 2026** · The local build is ready for an independent review. The competition submission is incomplete. Its required public repository, Infriqa deployment, hosted operating evidence and hosted walkthrough are outstanding.

| Criterion | Evidence in this delivery | What the jury still cannot verify |
|---|---|---|
| Design · 25% | The architecture diagram shows the service, queue, leased worker and isolated stores. The README also maps the independent recorded-trace checker used by both UI and CI. | Whether the running Infriqa service matches the intended topology and preserves its database across a restart. |
| Build · 30% | A browser reviewer accepts native retail traces. A CLI reproduces browser decisions. Ten Python tests and seven JavaScript tests pass. The GitHub workflow checks the tests, gates the candidate, builds staging and probes two complete jobs. | A successful run of that workflow on GitHub and a fresh credentialed model trial. |
| Operate · 30% | A local query benchmark reduced median job-selection time from 0.523 ms to 0.0033 ms on 12,020 rows. A forced lease expiry recovered on attempt two. The service exposes queue depth, verdicts and waiting time. A deployment probe collects the actual build and decisions. | Production latency, resilience, cost and public accessibility on Infriqa. |
| Practical value and originality · 10% | In an independent published trace, a store accepted a different keyboard. The application identifies the variant mismatch. A ten-trial archive makes holds, exclusions and successes visible. | Use by an independent support or engineering team. The benchmark corpus is small and simulated. |
| Demo · 5% | The offline app, an importable external example and a 48-second walkthrough cover the user journey. A judge can change a refund amount and rerun the fix. | A final video with the deployed Infriqa project, live diagnostics and deployment identifier. |

## What was exercised

- Original publisher records and minimized copies reproduced the same release decisions. The handpicked keyboard trial and the separate ten-trial batch share a task prompt. The judge should use the batch denominator of ten.
- Tested two refund candidates and metrics through the actual WSGI handlers and database. Browser-to-service HTTP and a public deployment require another environment. The local environment denied loopback client connections.
- Checked the standalone app in Edge. Opened the external case, selected another trial, requested a downloadable report, imported a valid file, rejected malformed input and exercised the refund correction, custom amount, outage, policy and manual amount controls. At 390 pixels the review fitted the viewport.
- Read `test-results.txt`, `featured-audit.json`, `published-audit.json`, `queue-benchmark.json` and `recovery.json` for the test and operational evidence. `WINNER-COMPARISON.md` lists the five comparable contest winners and the engineering choices informed by their projects.
- The operator can run `python verify-deployment.py https://YOUR-HOST --output infriqa-receipt.json` on their deployed service. It creates two fixture comparisons and records the results. A restart and reopening the recorded run IDs should also be captured for the final video.

# ReplayDesk submission material

## Problem and solution

A retail support agent can produce a reassuring reply while changing the wrong product or paying a refund twice. ReplayDesk gives engineers a release decision grounded in recorded store acknowledgements and simulated refund receipts.

The private refund workspace accepts an engineer's reconciled ledger JSON, persists authenticated reviews, identifies duplicate logical refunds and policy violations, and exports original and sandbox evidence. Its Python client and CLI can gate a release. The sandbox applies deterministic adapter safeguards to recorded settlements. A fresh run of the actual corrected adapter remains necessary.

The browser imports tau2 retail traces and compares the expected order, payment method and original-to-replacement item pairing against acknowledged changes. The Python service runs isolated reference and candidate refund trials under delayed confirmations, policy violations, declined payments and outages. Reports show PASS, BLOCK or HOLD with human-readable outcomes and technical evidence. A shared recorded-trace checker also runs in CI.

## Evidence inventory

- Public repository is https://github.com/bhaveshsingh3783-svg/ReplayDesk. December 9 source corrections were published on refund-workspace-verified and passed hosted CI.
- Public browser application is https://bhaveshsingh3783-svg.github.io/ReplayDesk/START-HERE.html. The existing hosted refund correction and ten-trial batch were exercised on December 9.
- Architecture is in architecture.svg and the repository README. Infriqa Studio inferred a Python service and SQLite database. Review alignment and persistent storage before production.
- QUALITY-BASELINE.json, PRODUCT-TESTS.txt, PRODUCT-BROWSER.json, PRODUCT-REVIEW.md and QUALITY-HTTP.json document this review. Existing queue-benchmark.json records a local indexed-query comparison. It is a historical local measurement.
- ReplayDesk-Walkthrough.mp4 is the existing short walkthrough. A final Design → Build → Operate recording with the actual Infriqa deployment remains to be made.

## Final recording sequence

Explain the refund-agent release problem. Import a refund export, inspect its duplicate operation and receipt timeline, compare adapter safeguards, and export both results. Identify the sample as synthetic and explain the required provider reconciliation. Reopen the review after a restart. Open the published exchange and identify the wrong keyboard. Audit the full batch and inspect a passing trial and a held trial. Run the refund error and correction using the same amount. Show the saved report after a service restart. Show the Infriqa architecture, deployment identity, endpoint and health metrics. Identify fixture execution and recorded model evidence explicitly. Close with the verified operational result and outstanding limitations.

## Submission validation

The current official Unstop description lists December 20, 2026 at 11:59 PM IST for final submission and weights Design 25 percent, Build 30 percent, Operate 30 percent, value 10 percent and demo 5 percent. It requires the overview, diagram, working build, deployment URL or recorded deployment demonstration, operational evidence, public repository and walkthrough. The separate organizer email required architecture, Preview and deployment by December 8. Continued eligibility needs organizer confirmation after that milestone. [Official listing](https://unstop.com/hackathons/infriqa-design-build-operate-challenge-infriqa-1829467/amp)

The current Infriqa application shows Not deployed. Current platform Preview success, persistent Infriqa hosting, final walkthrough and Unstop receipt remain unverified. The reviewed source passed hosted browser and container checks in GitHub run 48270766497. This file prepares the submission content. Submission has not been completed.

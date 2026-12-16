# ReplayDesk | Submission draft | 15 December 2026

**15 December update** — Refund Studio now credits payments that reached the correct customer even when a duplicate or prohibited split blocks the release. The new regression also checks misdirected payments.

## Problem and solution

A support agent can promise the right refund and still send the wrong amount. ReplayDesk lets retail engineers define what the customer is owed, run an agent against an isolated payment adapter and check actual simulated receipts. It shows how a lost confirmation leads to a duplicate, how much exposure that creates and whether a fresh run of the corrected adapter satisfies the same policy. A read-only inbox reconciles later evidence and preserves earlier decisions.

## What judges can reproduce

- **Design** - Open the [data-flow diagram and deployment guide](../ASSURANCE.md). One Python service and an append-only SQLite history keep the operating footprint small. The agent chooses an action and financial evaluation is deterministic.
- **Build** - Start Refund Studio, change the amount to INR 143.27 and test both retry strategies. Inspect the two trial exports for Sierra task 66. Import the bounded Qwen captures to compare fresh and reused keys. See the [local captioned walkthrough](Refund-Studio.mp4).
- **Operate** - Review [the independent trial results](external-retail.json), [four-client import and restore evidence](retail-http.json), [health and latency](QUALITY-HTTP.json), [browser checks](PRODUCT-BROWSER.json) and [historical queue optimization](queue-benchmark.json). In the read-only inbox a second receipt triggers a duplicate warning and a later reversal clears that incident. None of these records proves a production loss.
- **Source** - [Current repository](https://github.com/bhaveshsingh3783-svg/ReplayDesk) · [Earlier review commit](https://github.com/bhaveshsingh3783-svg/ReplayDesk/tree/e4559357254708a856167068a7c1a1a0cdc215eb) and [passing hosted release checks](https://github.com/bhaveshsingh3783-svg/ReplayDesk/actions/runs/49287428500). The earlier hosted check predates the balance correction. This revision adds the local video, screenshots, projected examples, additional validation utilities and current documentation. The [older browser demo](https://bhaveshsingh3783-svg.github.io/ReplayDesk/START-HERE.html) covers the legacy lab.

## Outstanding submission requirements

The separate December 8 milestone has passed. The current Studio session showed a ready Preview indicator, an empty graph and pending environment configuration. The actual preview yielded no usable interface. The application page showed no deployment, connected health or production endpoint. An earlier automatic approval review rejected Start deploy (Free) due to the degraded preview. Tickets tkt-0c9a3a71a87a and tkt-30cfe886a484 were previously submitted. Confirm continued eligibility with the organizers.

The captioned video is a walkthrough of local application screens. The cloud recording still needs to show the actual Infriqa architecture, verified checkout and build SHA, successful Preview, live or recorded deployment, health and a retained review after restart. Hide all secrets. Add an accessible video link, current architecture and deployment evidence to the Unstop portal. There is no confirmed submission receipt.

## Submission validation

The current official Unstop description lists December 20, 2026 at 11:59 PM IST for final submission and weights Design 25 percent, Build 30 percent, Operate 30 percent, value 10 percent and demo 5 percent. It requires the overview, diagram, working build, deployment URL or recorded deployment demonstration, operational evidence, public repository and walkthrough. The separate organizer email required architecture, Preview and deployment by December 8. Continued eligibility needs organizer confirmation after that milestone. [Official listing](https://unstop.com/hackathons/infriqa-design-build-operate-challenge-infriqa-1829467/amp)

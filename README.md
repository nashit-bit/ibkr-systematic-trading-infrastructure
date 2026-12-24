# IBKR systematic trading infrastructure

**An anonymised engineering case study: from systematic US-equity research to human-approved, broker-integrated execution.**

Nashit Javed · TradeSquire Labs | Client delivery and paper-trading infrastructure

The project addresses the operational gap between a historical strategy and a real trading workflow: data must be complete, eligibility must be reassessed, approval must be explicit, and broker state must be reconciled before an order is acted on. I led the research, Python implementation, broker integration, integration tests, and handover for a two-month client project.

This portfolio repository documents the delivered system at an architectural level and provides a **separate, runnable offline demonstration** of key safety and state-management concepts. It does not distribute client-owned source, signals, market data, or trading rules.

![Anonymised architecture: research and signal generation, Telegram review, risk gates, IBKR execution and broker-state recovery](docs/architecture.png)

## System responsibilities

| Layer | Delivered design |
|---|---|
| Research & validation | Systematic equity research, causal timing, frozen rules, historical portfolio simulation and a separate holdout evaluation |
| Market data integration | Multiple API integrations, exchange-session-aware ingestion, completed-session validation, and local cache updates |
| Portfolio construction | Ranked candidates, position and exposure controls, correlation checks, separate strategy-equity sizing authority and an independently managed market overlay |
| Human review | Telegram candidate inbox, one unresolved candidate at a time, approve/reject and detailed breakdown |
| Execution | Pre-open revalidation, IBKR paper-mode coordination, order acknowledgement, actual-fill accounting, and protective orders |
| Reliability | Persistent SQLite runtime state, restart reconciliation, unknown-state hard blocks, recovery handling and operational logging |
| Operations | Runtime supervisor, session scheduling, earnings-event refresh and deadline handling, start/status tooling and handover documentation |

The private implementation uses Python, IBKR's broker interface, Telegram's bot transport, local persistence, and external market-data and event APIs. Public descriptions name the integration roles rather than confidential provider identities or client-specific details.

## 1. Research to execution

The project began with research, not an assumption that an automated strategy was profitable. Alternative model families were investigated, timing defects were corrected, rules were frozen before the holdout evaluation, and portfolio-level constraints were distinguished from individual signal outcomes. The operational runtime then moved the research decision process into a scheduled workflow.

![Session lifecycle: completed-session scan, sequential human review, pre-open gates, intent, fills and protection](docs/lifecycle.png)

Approval is not permission to bypass other controls. The next-open coordinator reassesses the portfolio and broker state before submission; the actual fill, rather than the reference entry estimate, determines subsequent execution accounting. Protective orders and event-driven exits belong to the execution lifecycle, not the signal-generation layer.

## 2. Recovery and state integrity

A broker can fill an order while a client process is disconnected. A local database is therefore not authoritative on its own. The delivered recovery controller compares persisted records with IBKR positions, open orders and executions, classifies evidence, and prevents unsafe progression when the broker state is unknown.

![Read-only reconciliation classification diagram: saved intents and broker evidence lead to block, review, protect or reconciled](docs/recovery.png)

| Failure scenario | Intended system response |
|---|---|
| App restarts after submission | Inspect existing broker evidence before considering another submission |
| An order fills while disconnected | Detect confirmed fill and reconcile the persisted record |
| Protective stop is missing | Evaluate confirmed exposure and the permitted recovery path |
| Untracked broker exposure or ambiguous order | Block rather than silently adopt unknown state |
| Stale approval or failed entry gate | Do not submit |

The full production recovery controller has more cases than the illustration. See [architecture notes and boundaries](docs/ARCHITECTURE.md).

## 3. Runnable engineering demonstration

This is an independently written educational analogue of the control flow, not extracted client code. It uses fictional identifiers, a synthetic in-memory broker, and a persistent SQLite intent journal. It has no broker SDK, network calls, credentials, market data, strategy or live execution mode.

Requires Python 3.10+; **no third-party dependencies**.

```bash
python -m unittest discover -s tests -v
python demo.py
# Optional: use a NEW file path to demonstrate a persisted restart
python demo.py --db example-journal.db
```

The scenario approves candidate A, rejects B, passes illustrative pre-open gates, deduplicates a simulated order submission, simulates a fill while the application is offline, detects missing protection, reconciles a protected fill, then explicitly blocks unknown exposure.

| Step | Expected demonstration output |
|---|---|
| Sequential review | A approved; B rejected |
| Repeated submission | Exactly one simulated order |
| Restart audit | PROTECT — confirmed unprotected simulated fill |
| After simulated protection | RECONCILED |
| Unexpected external position | BLOCK — no automatic adoption |

[View complete recorded output](docs/demo-output.json) · [Read the demo source](demo.py) · [Inspect automated tests](tests/test_demo.py)

The demo intentionally consumes abstract gate decisions, supports distinct synthetic symbols and long entry intents only, and does **not** model live exits, exchange timing, partial-fill amendments, IBKR callbacks, market impact, portfolio formulas or real recovery mutations. It illustrates principles, not a safe live execution algorithm.

## Verification and evidence

The architecture was reconstructed from the final operational delivery's runtime, scheduling, scanner, approval transport, coordinator, position manager and recovery modules, plus their operating documentation. The delivery includes paper-mode controls and handover tooling; execution is disabled by default in its provided configuration. This description does not imply independently verified live results.

The public demonstration's test suite covers approval ordering, stale callbacks, rejected/expired candidates, pre-open gates, stable intent identity, duplicate submission, working/partial/full fills, missing protection, inconsistent broker evidence, unknown exposure and persistence across restart.

| Artifact | Role |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System responsibilities, trust boundaries, state transitions and operational limitations |
| [demo.py](demo.py) | Offline simulation, journal and read-only reconciliation |
| [tests/test_demo.py](tests/test_demo.py) | Automated standard-library regression tests |
| [docs/demo-output.json](docs/demo-output.json) | Deterministic demonstration trace |
| [docs/](docs/) | Rendered architecture diagrams and editable Graphviz sources |
| [.github/workflows/check.yml](.github/workflows/check.yml) | Repeatable offline CI configuration |

## Confidentiality and scope

Published: architectural knowledge, public integration names (IBKR and Telegram), engineering trade-offs, original educational demo, and synthetic evidence.

Not published: client identity, private repositories, private trading logic and parameters, original production code, API-provider identities outside the named public integrations, account information, market-data inputs, execution history, credentials, or private research results.

The public case study is not a trading product. No open-source license has been granted. No claim of live profitability is made.

**Author:** Nashit Javed · [LinkedIn](https://www.linkedin.com/in/nashitvalor/) · [GitHub profile](https://github.com/nashit-bit)

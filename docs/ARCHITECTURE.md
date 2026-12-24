# Architecture and evidence boundary

## Delivered system versus public demonstration

The delivered operational package is a Python-based systematic US-equity workflow. It uses a supervised, exchange-session-aware runtime, external market and event data, persistent local state, Telegram approval transport and Interactive Brokers paper-mode execution components. The public demonstration is new code implementing a small, independently testable educational analogue; none of the original client code, inputs or proprietary rules were copied.

| Operational component | Responsibility | Public representation |
|---|---|---|
| Runtime supervisor | Scheduling, startup recovery, after-close scan, pre-open execution cycle, event deadline window | Lifecycle diagram |
| Session data feed | Update completed regular-trading-hours data and validate requested session | Architecture diagram |
| Historical research and live scanner | Frozen strategy, candidate generation, research/runtime separation | Private model boundary |
| Portfolio and event checks | Candidate admission, portfolio limits, risk and event context; separate strategy sizing basis | Abstract boolean pre-open gates |
| Approval transport | Sequential candidate review, decisions and breakdown | Persistent ranked synthetic queue |
| Next-open coordinator | Coordinate stock and overlay actions; observe broker executions; protective orders | Simulated intent/submission/fill workflow |
| Position manager | Reconcile positions and protective stops; handle model and event-driven exits | Concept described; not implemented in demo |
| Recovery controller | Compare broker and local evidence, classify incomplete executions, handle permitted recovery | Read-only synthetic classifier |
| Operational tooling | Setup, runtime logging, monitoring, handover | Documentation only |

## Trust boundaries

- **Data:** completed exchange sessions are distinct from incomplete or stale data. Calendar events are refreshed and used by the operational system; a historical simulation may have incomplete event coverage.
- **Approval:** an approved candidate is not equivalent to an admitted order. Portfolio, timing, event and reconciliation checks still apply.
- **Broker:** actual broker orders, positions and executions are needed to resolve local intents. Neither a local record nor a transport acknowledgement by itself proves a fill.
- **Persistence:** persistent intent identity and state allow recovery after restarts; unknown external broker state fails closed instead of being silently adopted.
- **Operator:** connectivity, broker authentication and unresolved hard blocks may require human intervention. Paper-mode delivery is not proof of live deployment.

## Public demonstration state semantics

| Finding | Meaning in the synthetic example |
|---|---|
| REVIEW | Local intent exists but matching broker order is absent; no automatic retry |
| WAIT | Known order remains working, or a partial fill has matching protection |
| PROTECT | A matched synthetic fill exists and the simulated protective order is absent |
| RECONCILED | Confirmed full synthetic fill and exact matching protection |
| BLOCK | Unknown or inconsistent broker evidence, ambiguous stop size, or unsupported duplicate-symbol scope |

The classifier is read-only. The demonstration runner performs one synthetic protection operation only when all findings allow it. The database stores approval and intent records; the synthetic broker exists independently in memory during the simulated connection restart. A real broker persists state outside the application, whereas this demo does not persist synthetic broker state across process termination.

The code is deliberately single-process/single-writer, not a distributed scheduler or transactional broker integration. It has no deadlines calculated from wall-clock time; the demo calls expiration explicitly. It models no real order types, completed exits, fills pricing, credentials, network retries, or live order safety. The sample broker's idempotency is illustrative; real integrations require exchange/broker-specific identity and acknowledgement semantics.

## Validation scope

The original delivery's documentation distinguishes historical simulation and paper execution. The original private source was reviewed for the architecture described here, not republished or rerun against a broker. This repository contains new tests and a deterministic demo trace; tests prove only the public model's behavior under synthetic inputs. They do not certify production correctness, live fill quality, profitability, or suitability for real trading.

## Diagram sources

All diagrams have an editable Graphviz DOT source alongside the PNG. If Graphviz is installed, regenerate a diagram with `dot -Tpng docs/architecture.dot -o docs/architecture.png`, substituting the other filename for the lifecycle and recovery diagrams.

"""Offline architectural demonstration. No strategy, real brokerage adapter or network access."""
from __future__ import annotations

import argparse
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Snapshot:
    """Synthetic broker truth; orders keyed by durable intent identifier."""
    positions: dict[str, int]
    orders: dict[str, tuple[str, str, int]]  # intent -> (symbol, status, filled quantity)
    stops: dict[str, int]


@dataclass(frozen=True)
class Finding:
    intent: str
    action: str
    detail: str


class Journal:
    """Minimal persistent queue and execution intent ledger for the public demo."""

    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS queue(
                candidate TEXT PRIMARY KEY, symbol TEXT NOT NULL,
                priority INTEGER NOT NULL, session TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                decision TEXT NOT NULL DEFAULT 'PENDING'
                    CHECK(decision IN ('PENDING','APPROVED','REJECTED','EXPIRED'))
            );
            CREATE TABLE IF NOT EXISTS intents(
                intent TEXT PRIMARY KEY,
                candidate TEXT NOT NULL UNIQUE REFERENCES queue(candidate),
                symbol TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity > 0)
            );
        """)
        self.db.execute("PRAGMA foreign_keys = ON")

    def close(self):
        self.db.close()

    def add(self, candidate: str, symbol: str, priority: int, session: str, qty: int):
        with self.db:
            self.db.execute(
                "INSERT INTO queue(candidate,symbol,priority,session,quantity) VALUES(?,?,?,?,?)",
                (candidate, symbol, priority, session, qty),
            )

    def next_candidate(self, session: str):
        return self.db.execute(
            "SELECT * FROM queue WHERE session=? AND decision='PENDING' "
            "ORDER BY priority,candidate LIMIT 1", (session,),
        ).fetchone()

    def decide(self, session: str, candidate: str, approve: bool):
        """Accept just the current unresolved item; stale/replayed callbacks cannot advance it."""
        with self.db:
            current = self.next_candidate(session)
            if current is None or current["candidate"] != candidate:
                raise ValueError("not the current pending candidate")
            self.db.execute(
                "UPDATE queue SET decision=? WHERE candidate=? AND decision='PENDING'",
                ("APPROVED" if approve else "REJECTED", candidate),
            )

    def expire(self, session: str):
        with self.db:
            return self.db.execute(
                "UPDATE queue SET decision='EXPIRED' WHERE session=? AND decision='PENDING'",
                (session,),
            ).rowcount

    def prepare(self, candidate: str, session: str, *, session_ready: bool,
                risk_allowed: bool, broker_clean: bool):
        """Illustrative pre-open gate. Inputs are abstract booleans, not client risk rules."""
        if not all((session_ready, risk_allowed, broker_clean)):
            raise ValueError("gate refused; no order intent")
        with self.db:
            row = self.db.execute(
                "SELECT * FROM queue WHERE candidate=? AND session=? AND decision='APPROVED'",
                (candidate, session),
            ).fetchone()
            if row is None:
                raise ValueError("candidate not approved for this session")
            key = "demo:" + candidate
            self.db.execute(
                "INSERT OR IGNORE INTO intents VALUES(?,?,?,?)",
                (key, candidate, row["symbol"], row["quantity"]),
            )
            return key

    def intents(self):
        return list(self.db.execute("SELECT * FROM intents ORDER BY intent"))


class SimBroker:
    """In-memory synthetic broker. It cannot communicate with IBKR or any exchange."""

    def __init__(self):
        self.positions: dict[str, int] = {}
        self.orders: dict[str, tuple[str, str, int]] = {}
        self.stops: dict[str, int] = {}
        self.requested: dict[str, int] = {}

    def submit(self, intent: str, symbol: str, quantity: int):
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        if intent in self.orders:
            if self.orders[intent][0] != symbol or self.requested[intent] != quantity:
                raise ValueError("conflicting intent replay")
            return  # stable identity prevents duplicate simulated orders
        self.orders[intent] = (symbol, "WORKING", 0)
        self.requested[intent] = quantity

    def fill(self, intent: str, qty: int):
        symbol, status, prior = self.orders[intent]
        if status not in ("WORKING", "PARTIAL") or qty <= 0 or prior + qty > self.requested[intent]:
            raise ValueError("invalid fill")
        total = prior + qty
        self.orders[intent] = (
            symbol, "FILLED" if total == self.requested[intent] else "PARTIAL", total,
        )
        self.positions[symbol] = self.positions.get(symbol, 0) + qty

    def protect(self, symbol: str, quantity: int):
        if quantity <= 0 or quantity != self.positions.get(symbol, 0):
            raise ValueError("protection must equal confirmed simulated exposure")
        self.stops[symbol] = quantity

    def snapshot(self):
        return Snapshot(dict(self.positions), dict(self.orders), dict(self.stops))


def reconcile(journal: Journal, snap: Snapshot) -> list[Finding]:
    """Read-only illustration of fail-closed recovery, not a live recovery algorithm.

    Scope: distinct synthetic symbols, long entry intent, no exit lifecycle. Unknown
    orders, positions, state/quantity inconsistencies or protection ambiguity block.
    """
    intents = {row["intent"]: row for row in journal.intents()}
    unknown = set(snap.orders) - set(intents)
    if unknown:
        return [Finding(key, "BLOCK", "untracked broker order") for key in sorted(unknown)]
    symbols = [row["symbol"] for row in intents.values()]
    if len(set(symbols)) != len(symbols):
        return [Finding("ACCOUNT", "BLOCK", "demo requires distinct symbols")]
    if set(snap.positions) - set(symbols) or set(snap.stops) - set(symbols):
        return [Finding("ACCOUNT", "BLOCK", "untracked position or protective order")]
    findings = []
    for key, row in intents.items():
        symbol, desired = row["symbol"], row["quantity"]
        position = snap.positions.get(symbol, 0)
        stop = snap.stops.get(symbol, 0)
        order = snap.orders.get(key)
        if not order:
            # An intent alone is not proof that execution did not occur.
            action = "BLOCK" if position or stop else "REVIEW"
            findings.append(Finding(key, action, "no matching broker order; do not blindly resubmit"))
            continue
        broker_symbol, status, filled = order
        if (broker_symbol != symbol or not 0 <= filled <= desired or position != filled
                or stop < 0 or stop > position
                or status not in ("WORKING", "PARTIAL", "FILLED")
                or (status == "WORKING" and filled != 0)
                or (status == "PARTIAL" and not 0 < filled < desired)
                or (status == "FILLED" and filled != desired)):
            findings.append(Finding(key, "BLOCK", "broker evidence inconsistent with intent"))
        elif stop != 0 and stop != position:
            findings.append(Finding(key, "BLOCK", "existing protection quantity ambiguous"))
        elif position and not stop:
            findings.append(Finding(key, "PROTECT", "confirmed simulated fill needs matching protection"))
        elif status == "WORKING":
            findings.append(Finding(key, "WAIT", "working order; never submit again"))
        elif status == "PARTIAL":
            findings.append(Finding(key, "WAIT", "partial fill protected; monitor remaining quantity"))
        else:
            findings.append(Finding(key, "RECONCILED", "confirmed fill and matching protection"))
    return findings


def scenario(path: str = ":memory:"):
    """A reproducible, synthetic sequence demonstrating persistence and interruption."""
    journal = Journal(path)
    broker = SimBroker()
    events = []

    def record(stage, **data):
        events.append({"stage": stage, **data})

    try:
        # These are fictional identifiers, not historical symbols or client selections.
        session = "DEMO-SESSION"
        journal.add("A", "DEMO_A", 1, session, 10)
        journal.add("B", "DEMO_B", 2, session, 6)
        journal.decide(session, "A", True)
        journal.decide(session, "B", False)
        record("approval", approved="A", rejected="B")
        intent = journal.prepare("A", session, session_ready=True, risk_allowed=True, broker_clean=True)
        record("preopen", intent=intent)
        broker.submit(intent, "DEMO_A", 10)
        broker.submit(intent, "DEMO_A", 10)  # retry does not duplicate
        record("submission", orders=len(broker.orders))
        broker.fill(intent, 10)
        # App interruption: recreate the journal connection for a file-backed run.
        if path != ":memory:":
            journal.close()
            journal = Journal(path)
        before = reconcile(journal, broker.snapshot())
        record("restart_audit", findings=[f.__dict__ for f in before])
        if any(f.action == "BLOCK" for f in before):
            raise RuntimeError("blocked — no simulated mutation")
        if before == [Finding(intent, "PROTECT", "confirmed simulated fill needs matching protection")]:
            broker.protect("DEMO_A", broker.positions["DEMO_A"])
        record("after_protection", findings=[f.__dict__ for f in reconcile(journal, broker.snapshot())])
        broker.positions["UNTRACKED"] = 1
        record("unknown_exposure", findings=[f.__dict__ for f in reconcile(journal, broker.snapshot())])
        return events
    finally:
        journal.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="optional NEW SQLite path (must not already exist)")
    args = parser.parse_args()
    if args.db and args.db.exists():
        parser.error("--db must point to a new file")
    print(json.dumps(scenario(str(args.db) if args.db else ":memory:"), indent=2))


if __name__ == "__main__":
    main()

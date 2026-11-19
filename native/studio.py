"""Owner-configured Vids Studio queue and broker for an explicitly enabled browser."""

import argparse
import contextlib
import json
import re
import sqlite3
import sys
import threading
import time
import uuid
from pathlib import Path

from coordinator import CoordinationError
from fleet import FleetRegistry, identifier

PROFILE = json.loads((Path(__file__).resolve().parents[1] / "profile.json").read_text(encoding="utf-8"))["id"]
HEARTBEAT_LIMIT = 12
QUEUE_LIFETIME = 90
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS studio_profiles(profile TEXT PRIMARY KEY, enabled INTEGER NOT NULL, allow_create INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS studio_documents(profile TEXT, document TEXT, PRIMARY KEY(profile, document))",
    "CREATE TABLE IF NOT EXISTS studio_workers(profile TEXT PRIMARY KEY, worker TEXT, browser TEXT, seen REAL NOT NULL)",
    """CREATE TABLE IF NOT EXISTS studio_requests(request TEXT PRIMARY KEY, profile TEXT NOT NULL, action TEXT NOT NULL,
       document TEXT, state TEXT NOT NULL, created REAL NOT NULL, worker TEXT, result_doc TEXT, session TEXT, code TEXT, message TEXT)""",
    "CREATE INDEX IF NOT EXISTS studio_queue ON studio_requests(profile,state,created)",
    "CREATE INDEX IF NOT EXISTS studio_grants ON studio_requests(session,result_doc,state)",
)


class DispatchedError(CoordinationError):
    """The browser may already have opened or created a document."""

    outcome = "unknown"


def init(fleet):
    with fleet.transaction() as db:
        for ddl in SCHEMA:
            db.execute(ddl)


def document_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", value):
        raise CoordinationError("INVALID_DOCUMENT", "Expected a Google Vids document ID")
    return value


def configure(fleet, profile, enabled, document=None, allow_create=False):
    init(fleet)
    if document is not None:
        document_id(document)
    with fleet.transaction() as db:
        db.execute(
            "INSERT INTO studio_profiles VALUES (?,?,?) ON CONFLICT(profile) DO UPDATE SET enabled=excluded.enabled, allow_create=excluded.allow_create",
            (profile, enabled, allow_create),
        )
        if document:
            db.execute("INSERT OR IGNORE INTO studio_documents VALUES (?,?)", (profile, document))
        if not enabled:
            # Preserve request receipts for retry without reviving this authorization on re-enable.
            db.execute(
                "UPDATE studio_requests SET state='revoked_' || state WHERE profile=? AND state IN ('ready','sent')",
                (profile,),
            )
            db.execute(
                "UPDATE studio_requests SET state='failed',code='STUDIO_DISABLED',message='Studio was disabled' WHERE profile=? AND state='queued'",
                (profile,),
            )
    return {"enabled": enabled, "allowCreate": allow_create, "documentId": document}


def permitted(db, profile, action, doc):
    policy = db.execute("SELECT * FROM studio_profiles WHERE profile=? AND enabled", (profile,)).fetchone()
    if not policy:
        raise CoordinationError("STUDIO_DISABLED", "Enable Studio for this profile on the production machine")
    if (
        action == "open"
        and not db.execute("SELECT 1 FROM studio_documents WHERE profile=? AND document=?", (profile, doc)).fetchone()
    ):
        raise CoordinationError("STUDIO_DOCUMENT_NOT_ENROLLED", "This document is outside the configured Studio")
    if action == "create" and not policy["allow_create"]:
        raise CoordinationError("STUDIO_CREATE_DISABLED", "Studio is not configured to create new episodes")


def check_existing_owner(db, profile, doc):
    owner = db.execute(
        "SELECT b.binding,s.profile FROM bindings b LEFT JOIN sessions s ON s.session=b.session WHERE b.document=?",
        (doc,),
    ).fetchone()
    if owner is None:
        return
    has_studio = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_claims'").fetchone()
    if (
        owner["profile"] != profile
        or not has_studio
        or not db.execute("SELECT 1 FROM studio_claims WHERE binding=?", (owner["binding"],)).fetchone()
    ):
        raise CoordinationError("DOCUMENT_ALREADY_BOUND", "The episode belongs to a manual session or another profile")


def check_pause(db, doc):
    policy = json.loads(db.execute("SELECT value FROM settings WHERE key='policy'").fetchone()[0])
    paused_document = (
        doc and db.execute("SELECT 1 FROM sessions WHERE state='attached' AND paused AND document=?", (doc,)).fetchone()
    )
    if policy.get("paused") or paused_document:
        raise CoordinationError("FLEET_PAUSED", "New Studio browser operations are paused")


def worker_online(row, now):
    return bool(row and row["seen"] > now - HEARTBEAT_LIMIT)


def request(fleet, data, profile=PROFILE):
    rid = identifier(data.get("requestId"))
    action = data.get("action")
    doc = data.get("documentId")
    if data.get("profileId") != profile or action not in ("open", "create"):
        raise CoordinationError("INVALID_ARGUMENT", "Expected this profile and an open or create request")
    if action == "open":
        document_id(doc)
    elif doc is not None:
        raise CoordinationError("INVALID_ARGUMENT", "A new episode has no document ID yet")
    now = fleet.clock()
    with fleet.transaction() as db:
        row = db.execute("SELECT * FROM studio_requests WHERE request=?", (rid,)).fetchone()
        if row and (row["profile"], row["action"], row["document"]) != (profile, action, doc):
            raise CoordinationError("STUDIO_REQUEST_CONFLICT", "This request ID identifies a different operation")
        worker = db.execute("SELECT * FROM studio_workers WHERE profile=?", (profile,)).fetchone()
        if row:
            if row["state"] in ("ready", "revoked_ready"):
                return {
                    "state": "ready",
                    "requestId": rid,
                    "documentId": row["result_doc"],
                    "sessionId": row["session"],
                }
            if row["state"] == "failed":
                error_class = DispatchedError if row["worker"] else CoordinationError
                raise error_class(row["code"], row["message"])
            if row["state"] in ("sent", "revoked_sent") and (
                not worker_online(worker, now) or worker["worker"] != row["worker"]
            ):
                raise DispatchedError(
                    "STUDIO_OUTCOME_UNKNOWN",
                    "Browser disconnected after dispatch; inspect the episode before starting another request",
                )
            if row["state"] == "queued" and row["created"] < now - QUEUE_LIFETIME:
                raise CoordinationError("STUDIO_REQUEST_EXPIRED", "Queued request expired before dispatch")
        else:
            permitted(db, profile, action, doc)
            if action == "open":
                check_existing_owner(db, profile, doc)
            if not worker_online(worker, now):
                raise CoordinationError("STUDIO_OFFLINE", "Enable Studio in the extension of the chosen Chrome profile")
            check_pause(db, doc)
            db.execute(
                "INSERT INTO studio_requests (request,profile,action,document,state,created) VALUES (?,?,?,?,'queued',?)",
                (rid, profile, action, doc, now),
            )
        return {"state": "pending", "requestId": rid}


def studio_session_allowed(fleet, session, document, *, db=None):
    # Permit the caller to verify membership inside the same transaction as reserving the document.
    with contextlib.nullcontext(db) if db is not None else fleet.transaction() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_profiles'").fetchone():
            return False
        return bool(
            db.execute(
                """SELECT 1 FROM studio_requests r JOIN studio_workers w ON w.profile=r.profile AND w.worker=r.worker
            JOIN studio_profiles p ON p.profile=r.profile AND p.enabled
            JOIN sessions s ON s.session=r.session AND s.document=r.result_doc AND s.profile=r.profile AND s.browser=w.browser
            JOIN studio_documents d ON d.document=s.document AND d.profile=s.profile
            WHERE r.state='ready' AND s.state='attached' AND s.document=? AND s.session=? AND w.seen>?""",
                (document, session, fleet.clock() - HEARTBEAT_LIMIT),
            ).fetchone()
        )


class StudioWorker:
    def __init__(self, fleet, profile, browser):
        self.fleet = fleet
        self.profile = profile
        self.browser = identifier(browser)
        self.worker = str(uuid.uuid4())
        init(fleet)
        now = fleet.clock()
        with fleet.transaction() as db:
            prior = db.execute("SELECT * FROM studio_workers WHERE profile=?", (profile,)).fetchone()
            if worker_online(prior, now):
                raise CoordinationError("STUDIO_BUSY", "Another Studio browser is connected in this profile")
            db.execute("INSERT OR REPLACE INTO studio_workers VALUES (?,?,?,?)", (profile, self.worker, browser, now))

    def next(self):
        now = self.fleet.clock()
        with self.fleet.transaction() as db:
            if not db.execute(
                "UPDATE studio_workers SET seen=? WHERE profile=? AND worker=?", (now, self.profile, self.worker)
            ).rowcount:
                raise CoordinationError("STUDIO_DISCONNECTED", "Studio connection was replaced")
            if db.execute(
                "SELECT 1 FROM studio_requests WHERE worker=? AND state IN ('sent','revoked_sent')", (self.worker,)
            ).fetchone():
                return None
            row = db.execute(
                """SELECT * FROM studio_requests WHERE profile=? AND state='queued' AND created>=?
                                ORDER BY created,rowid LIMIT 1""",
                (self.profile, now - QUEUE_LIFETIME),
            ).fetchone()
            if not row:
                return None
            try:
                permitted(db, self.profile, row["action"], row["document"])
                if row["action"] == "open":
                    check_existing_owner(db, self.profile, row["document"])
                check_pause(db, row["document"])
            except CoordinationError as exc:
                db.execute(
                    "UPDATE studio_requests SET state='failed',code=?,message=? WHERE request=?",
                    (exc.code, str(exc), row["request"]),
                )
                return None
            db.execute(
                "UPDATE studio_requests SET state='sent',worker=? WHERE request=?", (self.worker, row["request"])
            )
            msg = {"type": "studio_request", "requestId": row["request"], "action": row["action"]}
            if row["document"]:
                msg["documentId"] = row["document"]
            return msg

    def finish(self, msg):
        rid = identifier(msg.get("requestId"))
        if msg.get("type") != "studio_result":
            raise CoordinationError("STUDIO_PROTOCOL", "Expected Studio result")
        with self.fleet.transaction() as db:
            row = db.execute(
                """SELECT r.* FROM studio_requests r JOIN studio_workers w ON w.worker=r.worker AND w.profile=r.profile
                                WHERE r.worker=? AND r.request=? AND r.state IN ('sent','revoked_sent')""",
                (self.worker, rid),
            ).fetchone()
            if not row:
                raise CoordinationError("STUDIO_PROTOCOL", "No matching dispatched request for this worker")
            try:
                if msg.get("ok") is not True:
                    reason = msg.get("error") or {}
                    code = str(reason.get("code") or "STUDIO_BROWSER_ERROR")
                    if not re.fullmatch(r"[A-Z_]{1,64}", code):
                        code = "STUDIO_BROWSER_ERROR"
                    raise CoordinationError(code, str(reason.get("message") or "Browser rejected Studio request")[:250])
                value = msg.get("result") or {}
                doc = document_id(value.get("documentId"))
                session = identifier(value.get("sessionId"))
                if row["action"] == "open" and row["document"] != doc:
                    raise CoordinationError("DOCUMENT_CHANGED", "Browser returned a different document")
                match = db.execute("SELECT * FROM sessions WHERE session=?", (session,)).fetchone()
                if match is None:
                    # driver.attach may finish slightly before its per-tab native host registers.
                    return False
                if (match["profile"], match["browser"], match["document"], match["state"]) != (
                    self.profile,
                    self.browser,
                    doc,
                    "attached",
                ):
                    raise CoordinationError(
                        "STUDIO_SESSION_MISMATCH", "Attachment does not match the selected browser and document"
                    )
                state = "revoked_ready"
                if row["state"] == "sent":
                    try:
                        permitted(db, self.profile, row["action"], row["document"])
                    except CoordinationError:
                        pass  # Keep the result as evidence; never grant access after policy revocation.
                    else:
                        db.execute("INSERT OR IGNORE INTO studio_documents VALUES (?,?)", (self.profile, doc))
                        state = "ready"
                db.execute(
                    "UPDATE studio_requests SET state=?,result_doc=?,session=? WHERE request=?",
                    (state, doc, session, rid),
                )
            except CoordinationError as exc:
                db.execute(
                    "UPDATE studio_requests SET state='failed',code=?,message=? WHERE request=?",
                    (exc.code, str(exc), rid),
                )
            return True

    def close(self):
        with self.fleet.transaction() as db:
            db.execute("DELETE FROM studio_workers WHERE profile=? AND worker=?", (self.profile, self.worker))


def serve(profile, hello, read_message, write_message):
    worker = StudioWorker(FleetRegistry(), profile, hello.get("browserInstanceId"))
    stop = threading.Event()

    def dispatch():
        try:
            while not stop.is_set():
                cmd = worker.next()
                if cmd:
                    write_message(cmd)
                stop.wait(1)
        except (OSError, CoordinationError, sqlite3.Error):
            stop.set()

    try:
        write_message({"type": "studio_ready"})
        dispatcher = threading.Thread(target=dispatch, daemon=True)
        dispatcher.start()
        while not stop.is_set():
            msg = read_message()
            deadline = time.monotonic() + 5
            while not worker.finish(msg):
                if time.monotonic() >= deadline:
                    worker.finish(
                        {
                            "type": "studio_result",
                            "requestId": msg["requestId"],
                            "ok": False,
                            "error": {
                                "code": "STUDIO_SESSION_UNVERIFIED",
                                "message": "Browser attachment was not registered in time; inspect the created document before retrying",
                            },
                        }
                    )
                    break
                stop.wait(0.1)
    finally:
        stop.set()
        worker.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    for cmd in ("enable", "disable"):
        config = subs.add_parser(cmd)
        config.add_argument("--profile", choices=[PROFILE], default=PROFILE)
        if cmd == "enable":
            config.add_argument("--document", help="Exact Google Vids document ID to enroll")
            config.add_argument("--allow-create", action="store_true")
    subs.add_parser("request")
    args = parser.parse_args()
    fleet = FleetRegistry()
    try:
        if args.command == "request":
            init(fleet)
            result = request(fleet, json.load(sys.stdin))
        else:
            result = configure(
                fleet,
                args.profile,
                args.command == "enable",
                getattr(args, "document", None),
                getattr(args, "allow_create", False),
            )
        print(json.dumps({"ok": True, "result": result}))
    except (OSError, ValueError, CoordinationError, sqlite3.Error) as exc:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": {
                        "code": getattr(exc, "code", "STUDIO_UNAVAILABLE"),
                        "message": str(exc),
                        "outcome": getattr(
                            exc, "outcome", "not_performed" if isinstance(exc, CoordinationError) else "unknown"
                        ),
                    },
                }
            )
        )


if __name__ == "__main__":
    main()

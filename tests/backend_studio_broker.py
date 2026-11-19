import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "native"))
from coordinator import CoordinationError
from fleet import FleetRegistry
from studio import StudioWorker, configure, request, studio_session_allowed, QUEUE_LIFETIME, PROFILE, DispatchedError


def uid():
    return str(uuid.uuid4())


class StudioBrokerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = time.time()
        self.fleet = FleetRegistry(self.tmp.name, clock=lambda: self.now)
        self.browser = uid()
        self.session = uid()
        self.fleet.register(self.session, PROFILE, "existing", self.browser, "/fake", "a" * 64, {})
        self.args = {"requestId": uid(), "profileId": PROFILE, "action": "open", "documentId": "existing"}
        configure(self.fleet, PROFILE, True, "existing", True)
        self.worker = StudioWorker(self.fleet, PROFILE, self.browser)

    def send(self, args=None):
        args = args or self.args
        self.assertEqual(request(self.fleet, args)["state"], "pending")
        cmd = self.worker.next()
        self.assertEqual(cmd["requestId"], args["requestId"])
        return cmd

    def finish(self, doc="existing", session=None, args=None):
        return self.worker.finish(
            {
                "type": "studio_result",
                "requestId": (args or self.args)["requestId"],
                "ok": True,
                "result": {"sessionId": session or self.session, "documentId": doc},
            }
        )

    def err(self, code, fn, *args):
        with self.assertRaises(CoordinationError) as ctx:
            fn(*args)
        self.assertEqual(ctx.exception.code, code)

    def test_open_requires_allowlist_browser_and_document(self):
        request_data = dict(self.args, documentId="unlisted")
        self.err("STUDIO_DOCUMENT_NOT_ENROLLED", request, self.fleet, request_data)
        self.send()
        self.assertIsNone(self.worker.next())
        self.assertFalse(studio_session_allowed(self.fleet, self.session, "existing"))
        bad = uid()
        self.fleet.register(bad, "other-profile", "existing", self.browser, "/x", "b" * 64, {})
        self.finish(session=bad)
        self.err("STUDIO_SESSION_MISMATCH", request, self.fleet, self.args)
        self.assertFalse(studio_session_allowed(self.fleet, bad, "existing"))

    def test_scope_lifecycle(self):
        self.send()
        self.assertTrue(self.finish())
        with self.fleet.transaction() as db:
            self.assertTrue(studio_session_allowed(self.fleet, self.session, "existing", db=db))
        self.err("STUDIO_REQUEST_CONFLICT", request, self.fleet, dict(self.args, documentId="other"))
        configure(self.fleet, PROFILE, False)
        self.assertFalse(studio_session_allowed(self.fleet, self.session, "existing"))
        configure(self.fleet, PROFILE, True, "existing")
        self.assertFalse(studio_session_allowed(self.fleet, self.session, "existing"))
        self.worker.close()
        self.assertFalse(studio_session_allowed(self.fleet, self.session, "existing"))

    def test_fence_revokes_access(self):
        self.send()
        self.finish()
        with self.fleet.transaction() as db:
            db.execute("UPDATE sessions SET state='fenced' WHERE session=?", (self.session,))
        self.assertFalse(studio_session_allowed(self.fleet, self.session, "existing"))

    def test_create_deduplicates_result(self):
        args = dict(profileId=PROFILE, requestId=uid(), action="create")
        self.send(args)
        for _ in range(3):
            self.assertIsNone(self.worker.next())
            self.assertEqual(request(self.fleet, args)["state"], "pending")
        news = uid()
        self.assertFalse(self.finish("new", news, args))
        self.fleet.register(news, PROFILE, "new", self.browser, "/x", "b" * 64, {})
        self.assertTrue(self.finish("new", news, args))
        self.assertEqual(
            request(self.fleet, args),
            {"state": "ready", "requestId": args["requestId"], "documentId": "new", "sessionId": news},
        )
        self.assertTrue(studio_session_allowed(self.fleet, news, "new"))
        configure(self.fleet, PROFILE, True)
        self.err("STUDIO_CREATE_DISABLED", request, self.fleet, dict(args, requestId=uid()))
        self.assertEqual(request(self.fleet, dict(self.args, requestId=uid(), documentId="new"))["state"], "pending")

    def test_pause_between_queue_and_dispatch(self):
        self.assertEqual(request(self.fleet, self.args)["state"], "pending")
        with self.fleet.transaction() as db:
            db.execute("UPDATE sessions SET paused=1 WHERE session=?", (self.session,))
        self.assertIsNone(self.worker.next())
        self.err("FLEET_PAUSED", request, self.fleet, self.args)

    def test_lost_result_never_redispatches(self):
        args = dict(profileId=PROFILE, requestId=uid(), action="create")
        self.send(args)
        self.worker.close()
        self.err("STUDIO_OUTCOME_UNKNOWN", request, self.fleet, args)
        worker = StudioWorker(self.fleet, PROFILE, self.browser)
        self.assertIsNone(worker.next())
        self.err("STUDIO_OUTCOME_UNKNOWN", request, self.fleet, args)

    def test_no_background_dispatch_after_queued_request_expired(self):
        request(self.fleet, self.args)
        self.now += QUEUE_LIFETIME + 1
        self.assertIsNone(self.worker.next())
        self.err("STUDIO_REQUEST_EXPIRED", request, self.fleet, self.args)

    def test_disable_while_create_is_in_flight(self):
        args = dict(profileId=PROFILE, requestId=uid(), action="create")
        self.send(args)
        configure(self.fleet, PROFILE, False)
        configure(self.fleet, PROFILE, True, "existing", True)
        news = uid()
        self.fleet.register(news, PROFILE, "lost", self.browser, "/x", "a" * 64, {})
        self.assertTrue(self.finish("lost", news, args))
        self.assertEqual(request(self.fleet, args)["documentId"], "lost")
        self.assertFalse(studio_session_allowed(self.fleet, news, "lost"))
        self.err(
            "STUDIO_DOCUMENT_NOT_ENROLLED", request, self.fleet, dict(self.args, requestId=uid(), documentId="lost")
        )
        self.assertIsNone(self.worker.next())

    def test_browser_timeout_retains_unknown_outcome(self):
        args = dict(profileId=PROFILE, requestId=uid(), action="create")
        self.send(args)
        self.worker.finish(
            {
                "type": "studio_result",
                "requestId": args["requestId"],
                "ok": False,
                "error": {"code": "NAVIGATION_TIMEOUT", "message": "Timed out after creation"},
            }
        )
        self.worker.close()
        with self.assertRaises(DispatchedError) as lost:
            request(self.fleet, args)
        self.assertEqual(lost.exception.outcome, "unknown")

    def test_manual_owner_detected_before_offline_and_without_studio_claims(self):
        self.worker.close()
        with self.fleet.transaction() as db:
            db.execute("DROP TABLE IF EXISTS studio_claims")
            db.execute(
                "INSERT INTO bindings VALUES (?,?,?,?,?,?,?)",
                (uid(), "existing", self.session, "not-exposed", uid(), "owner", self.now),
            )
        self.err("DOCUMENT_ALREADY_BOUND", request, self.fleet, self.args)
        with self.fleet.transaction() as db:
            self.assertIsNone(
                db.execute("SELECT 1 FROM studio_requests WHERE request=?", (self.args["requestId"],)).fetchone()
            )

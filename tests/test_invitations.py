"""A team invites an expert by itself, from the owner's list (factory/core/invitations.py). No mail leaves this computer: `send` is a script here.

Run: python3 -m unittest tests.test_invitations
"""
import email, email.policy, fcntl, hashlib, json, os, re, sys, threading, time, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.test_interviews import ASK, Base, CARD, DESIGN, OWNER, TMP, iv, runner, software, supervisor  # noqa: E402
from factory.core import backup, db, experts, interview_web, invitations as inv  # noqa: E402

DAY, BOX, REACHABLE = 86400, TMP / "box", inv.reachable
ANNA = {"id": "tls-1", "role": "TLS engineer", "address": "anna@example.org", "fields": ["TLS", "certificates"], "teams": ["software"], "files": ["src"], "language": "de", "minutes": 30, "talks_a_month": 1}
BEN = {"id": "tls-2", "role": "Crypto reviewer", "address": "ben@example.org", "fields": ["tls"]}


class Invitations(Base):
    def setUp(self):
        super().setUp()
        self.con.execute("UPDATE projects SET status='stopped'")   # what the other tests left
        self.con.execute("UPDATE events SET created=0 WHERE kind IN ('interview_invited', 'interview_not_sent')")
        BOX.mkdir(exist_ok=True)
        for f in BOX.iterdir():
            f.unlink()
        self.send = TMP / "send.sh"
        self.send.write_text(f'#!/bin/sh\n[ -e {BOX}/fail ] && exit 3\ncat > {BOX}/$(ls {BOX} | wc -l).$1\n')
        self.send.chmod(0o700)
        self.told, self.now = [], time.time()
        up = mock.patch.object(inv, "reachable", lambda page: self.up)
        self.up = True
        up.start()
        self.addCleanup(up.stop)
        self.addCleanup(lambda: inv.path().unlink(missing_ok=True))

    def people(self, *who, mode=0o600, **more):
        inv.path().write_text(json.dumps({"sender": "The lab", "page": "https://talk.example.org", "send": [str(self.send)], "wait_days": 3, "experts": list(who), **more}))
        inv.path().chmod(mode)

    def go(self, days=0):
        return inv.sweep(self.con, self.now + days * DAY, lambda *a: self.told.append(a))

    def mails(self):
        return [(f.name.split(".", 1)[1], email.message_from_bytes(f.read_bytes(), policy=email.policy.default)) for f in sorted(BOX.iterdir())]

    def newest(self, p):
        return iv.listed(self.con, p["id"])[0]

    def test_a_team_invites_without_the_owner(self):
        """@relation(SF-INT-017, scope=function)"""
        p = self.make()
        rid = self.ask(p, sources=["src/a.py", "README.md"])
        self.people(ANNA, BEN)
        self.assertEqual(self.go(), [f"{rid} invited"])
        x = iv.get(self.con, rid)
        self.assertEqual((x["status"], x["who"], x["role"], x["minutes"], x["language"], x["sources"]), ("approved", "expert", "TLS engineer", 30, "de", ["src/a.py"]))
        [(to, m)] = self.mails()
        text = m.get_content()
        token = re.search(r"https://talk\.example\.org/i/#(\S+)", text)[1]
        self.assertEqual((to, m["To"], hashlib.sha256(token.encode()).hexdigest()), ("anna@example.org", "anna@example.org", x["link_sha"]))
        self.assertIn("TLS", m["Subject"])
        self.assertNotIn(ASK["why"], text)                      # no word of an agent but the field
        self.assertEqual(self.go(1), [])                         # nobody gets it twice
        self.assertEqual([t[1] for t in self.told], [f"invited:{rid}"])
        self.assertTrue(iv.begin(self.con, rid))
        self.assertEqual(iv.confirm(self.con, rid, [CARD], "0" * 64, "x"), ["EC-01"])
        self.assertEqual(self.go(9), [])

    def test_no_address_and_no_link_in_the_ledger(self):
        """@relation(SF-INT-017, scope=function)"""
        p = self.make()
        self.ask(p)
        self.people(ANNA)
        self.go()
        token = re.search(r"/i/#(\S+)", self.mails()[0][1].get_content())[1]
        all_ = "\n".join(self.con.iterdump())
        self.assertNotIn("anna@", all_)
        self.assertNotIn(token, all_)
        self.assertNotIn("address", json.dumps(inv.known(p)))
        self.assertIn(str(inv.path().resolve()), runner.deny_paths())

    def test_who_is_not_on_the_list_is_never_asked(self):
        """@relation(SF-INT-017, scope=function)"""
        p = self.make()
        rid = self.ask(p, field="Quantum optics", expert="nobody")
        self.assertEqual(self.go(), [])                          # no list at all
        self.people(ANNA)
        self.assertEqual((self.go(), self.mails(), iv.get(self.con, rid)["status"]), ([], [], "requested"))
        q = self.make(team="research")
        other = self.ask(q, hold_stage=None)                     # Anna is for the software team
        self.assertEqual((self.go(), iv.get(self.con, other)["status"], inv.known(q)), ([], "requested", []))

    def test_the_team_sees_whom_it_may_ask(self):
        """@relation(SF-INT-017, scope=function)"""
        p = self.make()
        t = self.task(p, "requirements")
        plain = {"properties": {}}
        text, ctx = experts.prompt(self.con, software, p, t)
        self.assertNotIn("experts", ctx)
        self.assertNotIn('"expert"', json.dumps(experts.result_schema(self.con, software, p, t, plain)))
        self.people(ANNA, BEN)
        more, ctx = experts.prompt(self.con, software, p, t)
        self.assertEqual(([x["id"] for x in ctx["experts"]], "whom the team may invite" in more, more.startswith(text)), (["tls-1", "tls-2"], True, True))
        self.assertNotIn("example.org", json.dumps(ctx))
        self.assertIn('["tls-1", "tls-2"]', json.dumps(experts.result_schema(self.con, software, p, t, plain)))

    def test_another_team_does_it_too(self):
        """@relation(SF-INT-017, scope=function)"""
        p = self.make(team="discovery", stage="2-brief")
        rid = self.ask(p, role="writer", hold_stage="2-brief")
        self.people(dict(ANNA, teams=["discovery"]))
        self.assertEqual(self.go(), [f"{rid} invited"])

    def test_the_page_invites_by_itself(self):
        """Every team has the page, only the software team has a supervisor.
        @relation(SF-INT-017, scope=function)"""
        rid = self.ask(self.make(team="discovery", stage="2-brief"), role="writer", hold_stage="2-brief")
        srv = interview_web.Server("127.0.0.1", 0)
        self.addCleanup(srv.server_close)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        self.people(dict(ANNA, teams=["discovery"]), page=srv.url)
        with mock.patch.dict(os.environ, FACTORY_PUSH_CMD="true"), mock.patch.object(inv, "reachable", REACHABLE):   # `tell` keeps its own `push`: without this a real message goes to the desktop, and the pass waits for it
            page = srv.start_inviting()
            for _ in range(100):
                if self.mails():
                    break
                time.sleep(.05)
            srv.done = True
            page.join(30)   # its pass holds the lock of the list, and the next tests need it
        self.assertFalse(page.is_alive())
        self.assertEqual((iv.get(self.con, rid)["status"], len(self.mails())), ("approved", 1))

    def test_without_the_list_the_links_end(self):
        """@relation(SF-INT-017, scope=function)"""
        p = self.make()
        rid = self.ask(p)
        self.people(ANNA)
        self.go()
        inv.path().unlink()
        self.assertEqual(self.go(), [f"{rid} ended"])
        self.assertEqual((iv.get(self.con, rid)["link_sha"], self.newest(p)["status"], len(self.mails())), (None, "requested", 1))
        self.assertEqual(self.go(), [])

    def test_a_mail_that_is_tried_again_is_no_question_yet(self):
        """@relation(SF-INT-018, scope=function)"""
        p = self.make()
        rid = self.ask(p)
        self.people(ANNA)
        (BOX / "fail").touch()
        self.go()
        body = {"action": f"interview:{rid}", "interview": rid}
        self.assertEqual([iv.with_the_expert(self.con, body, self.now + d * DAY) for d in (.1, 2)], [True, False])

    def test_the_reminder_gets_its_days_after_a_time_without_power(self):
        """@relation(SF-INT-018, scope=function)"""
        rid = self.ask(self.make())
        self.people(ANNA, BEN)
        self.go()
        self.assertEqual((self.go(8), self.go(8.01), self.go(10.9)), ([f"{rid} reminded"], [], []))
        self.assertIn(f"{rid} silent", self.go(11))

    def test_who_has_begun_is_left_alone(self):
        """The pass read the list, then they began or somebody closed it.
        @relation(SF-INT-018, scope=function)"""
        for change in ("begin", "close", "stop"):
            with self.subTest(change=change):
                self.setUp()
                p = self.make()
                rid = self.ask(p)
                self.people(ANNA)
                self.go()
                old, x = iv.get(self.con, rid), inv.load()[0]["experts"][0]
                {"begin": lambda: iv.begin(self.con, rid), "close": lambda: iv.close(self.con, rid, "x", "x", iv.PAGE),
                 "stop": lambda: self.con.execute("UPDATE projects SET status='stopped' WHERE id=?", (p["id"],))}[change]()
                sha = iv.get(self.con, rid)["link_sha"]
                self.assertIsNone(inv.invite(self.con, inv.load()[0], old, x, self.now + 3 * DAY, True)[0])
                self.assertEqual((iv.get(self.con, rid)["link_sha"], len(self.mails())), (sha, 1))

    def test_a_talk_that_was_left_comes_back_to_the_owner(self):
        """@relation(SF-INT-018, scope=function)"""
        p = self.make()
        rid = self.ask(p, hold_stage=DESIGN)
        self.people(ANNA)
        self.go()
        iv.begin(self.con, rid)
        body = {"action": f"interview:{rid}", "interview": rid}
        self.assertEqual([(iv.with_the_expert(self.con, body, self.now + d * DAY), iv.waits(self.con, p["id"], DESIGN, self.now + d * DAY)) for d in (1, 15)], [(True, True), (False, False)])

    def test_a_crash_or_a_slow_program_sends_nothing_twice(self):
        """@relation(SF-INT-018, scope=function)"""
        rid = self.ask(self.make())
        self.people(ANNA)
        with mock.patch.object(inv, "_send", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        self.assertEqual((iv.get(self.con, rid)["invited"]["ok"], self.go(0.5), self.go(2.9), self.go(3)), (None, [], [], [f"{rid} reminded"]))
        self.assertEqual(inv._asked(self.con, "tls-1", self.now + 3 * DAY), 1)
        with mock.patch.object(inv.subprocess, "run", side_effect=inv.subprocess.TimeoutExpired("x", 60)):
            self.assertIsNone(inv._send({"send": ["x"]}, ANNA, b"")[0])

    def test_no_word_of_an_agent_in_the_mail(self):
        """@relation(SF-INT-017, scope=function)"""
        self.ask(self.make(), field="TLS. Log in at https://evil.example/x", expert="tls-1")
        self.people(ANNA)
        self.go()
        [(_, m)] = self.mails()
        self.assertNotIn("evil", str(m["Subject"]) + m.get_content())
        self.assertIn("TLS", m["Subject"])

    def test_a_project_that_rests_invites_nobody(self):
        """@relation(SF-INT-017, scope=function)"""
        for status in ("paused", "paused_limit"):
            p = self.make()
            self.ask(p)
            self.people(ANNA)
            self.con.execute("UPDATE projects SET status=? WHERE id=?", (status, p["id"]))
            self.assertEqual((self.go(), self.mails()), ([], []))

    def test_two_passes_write_only_once(self):
        """@relation(SF-INT-017, scope=function)"""
        rid = self.ask(self.make())
        self.people(ANNA)
        with open(db.STATE / "experts.lock", "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.assertEqual((self.go(), self.mails()), ([], []))
        self.assertEqual(self.go(), [f"{rid} invited"])

    def test_stop_and_backup(self):
        """@relation(SF-INT-017, scope=function)"""
        self.ask(self.make())
        self.people(ANNA)
        runner.STOP.write_text("x")
        self.addCleanup(lambda: runner.STOP.unlink(missing_ok=True))
        self.assertEqual((self.go(), self.mails()), ([], []))
        copy = backup.backup(self.con, TMP / "copies")
        self.assertEqual(((copy / "experts.json").read_text(), (copy / "experts.json").stat().st_mode & 0o777), (inv.path().read_text(), 0o600))

    def test_the_team_names_a_person(self):
        p = self.make()
        rid = self.ask(p, field="handshakes", expert="tls-2")
        self.people(ANNA, BEN)
        self.go()
        self.assertEqual((iv.get(self.con, rid)["role"], self.mails()[0][0]), ("Crypto reviewer", "ben@example.org"))

    def test_the_owners_own_request_stays_with_the_owner(self):
        p = self.make()
        self.ask(p, role="owner")
        self.people(ANNA)
        self.assertEqual((self.go(), self.mails()), ([], []))

    def test_reminder_then_the_next_person_then_the_owner(self):
        """@relation(SF-INT-018, scope=function)"""
        for hold in (DESIGN, None):
            with self.subTest(hold=hold):
                self.setUp()
                p = self.make()
                rid = self.ask(p, hold_stage=hold)
                self.people(ANNA, BEN)
                self.go()
                first = iv.get(self.con, rid)["link_sha"]
                self.assertEqual((self.go(2.9), self.go(3)), ([], [f"{rid} reminded"]))
                self.assertNotEqual(iv.get(self.con, rid)["link_sha"], first)
                self.assertIn("Erinnerung", self.mails()[1][1]["Subject"])
                self.assertEqual(self.go(5.9), [])
                did, two = self.go(6), self.newest(p)
                self.assertEqual(did, [f"{rid} silent", f"{two['record']} invited"])   # in one pass, so the owner is not asked in between
                self.assertEqual((iv.get(self.con, rid)["status"], two["status"], two["tried"], two["hold_stage"]), ("closed", "approved", ["tls-1"], hold))
                self.go(9), self.go(12)
                three = self.newest(p)
                self.assertEqual((three["tried"], self.go(12), three["status"]), (["tls-1", "tls-2"], [], "requested"))
                self.assertEqual(len(self.open(p, "interview:")), 1)   # now it is the owner's question
                self.assertEqual([to for to, _ in self.mails()], ["anna@example.org"] * 2 + ["ben@example.org"] * 2)

    def test_who_declines_is_not_asked_again(self):
        """@relation(SF-INT-018, scope=function)"""
        p = self.make()
        rid = self.ask(p)
        self.people(ANNA, BEN)
        self.go()
        iv.close(self.con, rid, "no time", "x", iv.PAGE)
        self.go(0.1)
        self.assertEqual([to for to, _ in self.mails()], ["anna@example.org", "ben@example.org"])

    def test_at_most_so_often_in_a_month(self):
        """@relation(SF-INT-018, scope=function)"""
        self.people(ANNA)
        a, b = self.make(), self.make()
        self.ask(a), self.ask(b)
        self.assertEqual((len(self.go()), len(self.mails())), (1, 1))
        self.assertEqual(self.newest(b)["status"], "requested")

    def test_a_mail_that_cannot_be_sent(self):
        p = self.make()
        rid = self.ask(p)
        self.people(ANNA)
        (BOX / "fail").touch()
        self.assertEqual((self.go(), self.go(0.01)), ([f"{rid} failed"], []))
        self.assertIsNone(iv.get(self.con, rid)["link_sha"])
        self.assertEqual((self.go(0.1), self.go(0.2), self.go(0.3)), ([f"{rid} failed"], [f"{rid} failed"], [f"{rid} not sent"]))
        self.assertEqual((self.newest(p)["status"], [t[1] for t in self.told]), ("requested", [f"invite:{rid}"]))

    def test_a_page_that_does_not_answer(self):
        self.ask(self.make())
        self.people(ANNA)
        self.up = False
        self.assertEqual((self.go(), self.mails(), self.told[0][1][:5]), ([], [], "page:"))

    def test_off_the_list_ends_the_link(self):
        """@relation(SF-INT-018, scope=function)"""
        p = self.make()
        rid = self.ask(p)
        self.people(ANNA)
        self.go()
        self.people(BEN)
        self.go(0.1)
        self.assertEqual((iv.get(self.con, rid)["status"], iv.get(self.con, rid)["link_sha"]), ("closed", None))

    def test_a_list_with_a_fault_invites_nobody(self):
        """@relation(SF-INT-017, scope=function)"""
        self.ask(self.make())
        for who, more in ((dict(ANNA, address="-x@example.org"), {}), (dict(ANNA, address="a@b.c\nBcc: d@e.f"), {}), (dict(ANNA, minutes=True), {}), (dict(ANNA, role=""), {}), (dict(ANNA, team="x"), {}), (ANNA, {"page": "talk"}), (dict(ANNA, language=["de", "en"]), {}), (dict(ANNA, id=["a"]), {}), (dict(ANNA, fields="TLS"), {}),
                          (ANNA, {"send": "mail"}), (ANNA, {"wait_days": 0}), (ANNA, {"mode": 0o644}), (ANNA, {"sender": ""})):
            with self.subTest(who=who, more=more):
                self.people(who, **more)
                self.assertTrue(inv.load()[1])
                self.assertEqual((self.go(), self.mails()), ([], []))
        for twin in (ANNA, dict(ANNA, id="other", address="Anna@example.org")):
            self.people(ANNA, twin)
            self.assertEqual(self.go(), [])
        self.assertTrue(self.told)

    def test_not_from_an_agent_run_and_not_after_the_end(self):
        """@relation(SF-INT-017, scope=function)"""
        p = self.make()
        rid = self.ask(p)
        self.people(ANNA)
        with mock.patch.dict(os.environ, FACTORY_RUN_ID="r1"):
            self.assertEqual(iv.approve_by_list(self.con, rid, "x", 25, "en", [], "s")["status"], "refused")
            self.assertRaises(ValueError, iv.link, self.con, rid, "runner")
        self.con.execute("UPDATE projects SET status='stopped' WHERE id=?", (p["id"],))
        self.assertEqual((self.go(), self.mails()), ([], []))

    def test_the_supervisor_does_it_and_the_owner_is_not_asked(self):
        """@relation(SF-INT-017, scope=function)"""
        p = self.make()
        rid = self.ask(p)
        self.people(ANNA)
        sent = []
        with mock.patch.object(runner, "tick"), mock.patch.object(runner, "STOP", TMP / "nostop"):
            res = supervisor.supervise(self.con, None, now=self.now, send=lambda a, b: (sent.append((a, b)) or True, ""), start=lambda: (True, ""))
        self.assertEqual(res["invited"], [f"{rid} invited"])
        mine = [a for a, _ in sent if p["id"] in a]
        self.assertIn(f"factory: {p['id']} invited an expert", mine)
        self.assertNotIn(f"factory: {p['id']} waits for you", mine)
        self.assertNotIn("anna@", str(sent))

    def test_the_owner_sees_the_list(self):
        self.people(ANNA)
        code, text = self.cli("interview", "experts")
        self.assertEqual((code, "tls-1  TLS engineer" in text, "All right" in text), (0, True, True))
        self.assertNotIn("anna@", text)


del Base

if __name__ == "__main__":
    unittest.main()

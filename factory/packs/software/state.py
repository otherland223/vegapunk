"""The state of a software project, worked out from its records and never stored.

A project has parts: requirements, offers (what a package gives to the others), the check plan, tests and packages. `parts` reads them
from the accepted papers and the files on main. Facts are what happened: a task started or ended, somebody reported an error, the owner
answered. `state(project, record)` is a pure function of both: the same parts and facts give the same answer, on every machine.

    project = {part: {"kind": requirement|offer|plan|test|package, "depends": [parts], "file": name, "offer": the package's own offer,
                      "after": the packages whose code must have passed once before this one is made for the first time}}
    record  = the facts, oldest first:
      {"type":"content","parts":{..},"made":[..]}         the parts as they are on main now, each with its "version". `made`: just written.
                                                          A requirement, offer or test that is no longer there is `gone` until a review agrees
      {"type":"report","id":n,"parts":[..],"how":"shown"|"judged"|"owner"|"wish"}    shown = a program shows it. "task": the round in which
                                                          a maker found it. When the error is in another part, that round does not count.
                                                          The same id again: a report that waited for the owner goes to the judges
      {"type":"start","task":n,"kind":k,"target":t,"part":p}
      {"type":"result","task":n,"outcome":o,"version":v,"part":p}      outcome by kind:
          work, author: "written" + version, "failed", author only: "more" + part     check, review, whole, verify, release: "passed", "failed"
          judge: "error", "none", "owner" = only the owner can decide it
      {"type":"lost","task":n}   {"type":"assume","id":n,"part":p}   {"type":"limit"}   {"type":"answer","question":q,"choice":c}   {"type":"release"}
      {"type":"reopen"}                                   work goes on after a release
      {"type":"cut"}                                      the requirements are too large: all of them need work again, and what was reported about them ends
      a judge or the owner may decide on other `parts` than the report names: the result or the answer then holds them

`work` and `check` are the tasks of a part outside a repair, `author` and `review` those inside one.
"""

KINDS = ["requirement", "offer", "plan", "test", "package"]
STEPS = ["Requirements", "Design", "Tests", "Build", "Verify", "Release"]
DONE = ("finished", "set aside")
GONE = "gone"      # the version of a part that its author removed and nobody has reviewed yet
ROUNDS = 3         # failed rounds, then the owner is asked. The third repair of one part asks him too
REPAIRS = 3        # repairs in one of the steps before Build that judges agreed to. Later reports wait for the next step
CHECKS = 8         # failed checks of the whole or of Verify in a row, then everything stops
OPEN = ("decided", "asked", "more")   # a repair. `asked`: the owner decides, `more`: its author wants to change one more part
UNDECIDED = ("report", "owner")       # a report that a judge or the owner has not decided yet


def task_key(kind, target):
    """Failed rounds are counted per part, per judged report, and for the check of the whole, Verify and the release."""
    return f"part:{target}" if kind in ("work", "check") else f"judge:{target}" if kind == "judge" else kind


def rounds(repair):
    """The failed rounds of a repair. A job for several of its parts ("7/REQ-001", "7/REQ-002") is one round."""
    return len({str(t).split("/")[0] for t in repair["rounds"]})


class State:
    """The facts so far, one `add` after the other."""

    def __init__(self, project):
        self.time = 0
        self.version, self.proofs, self.marks = {}, {}, {}
        self.made, self.running, self.reports = set(), {}, {}
        self.built = set()                               # the parts that have passed once
        self.dropped, self.aside = set(), set()          # requirements the owner set aside, and all parts only they need
        self.agreed = {}                                 # step -> repairs that started because the judges agreed
        self.failed, self.repaired = {}, {}              # the tasks of failed rounds outside repairs, repairs of each part
        self.passed, self.verified, self.bad_checks = set(), set(), 0
        self.halted, self.ended, self.step, self.assumed = False, False, 0, {}
        self.set_parts(project)
        self.parts = self.part_states()

    def set_parts(self, project):
        self.project = project
        self.order = sorted(project, key=lambda p: (KINDS.index(project[p]["kind"]), p))
        self.plans = [p for p in self.order if project[p]["kind"] == "plan"]
        self.version = {p: project[p].get("version", self.version.get(p)) for p in self.order}
        self.need = needed_by(project)
        self.find_aside()

    def find_aside(self):
        """What only such requirements need. When no requirement needs a part any more, it goes with what it depends on."""
        self.aside = set()
        for p in self.order:
            if p not in self.plans and (self.need[p] <= self.dropped if self.need[p] else self.aside & set(self.project[p]["depends"])):
                self.aside.add(p)

    # ---- what a proof is about

    def seen(self, part, version):
        """The versions a proof of this part names: its own and those of all it depends on."""
        return (part, version.get(part), *((q, version.get(q)) for q in self.project[part]["depends"]))

    def whole(self):
        return (tuple(sorted((p, v or "") for p, v in self.version.items())), tuple(sorted(self.aside)))

    def proof(self, part):
        """"passed", "failed" or None, for exactly the present versions. A decided error is newer than the proofs before it."""
        found = self.proofs.get(self.seen(part, self.version))
        mark = self.marks.get((part, self.version[part]))
        if mark and not (found and found[1] > mark[0]):
            return mark[1]
        return found and found[0]

    def open_repairs(self):
        return [r for r in self.reports.values() if r["status"] in OPEN]

    def free(self, part, states):
        """All it depends on is finished, and a package also needs a check plan."""
        if self.project[part]["kind"] == "package" and not any(self.version[q] for q in self.plans):
            return False
        if self.version[part] is None and not all(self.version.get(q) and q in self.built or q in self.aside for q in self.project[part].get("after", [])):
            return False
        return all(states[q] in DONE for q in self.project[part]["depends"])

    def part_states(self):
        """The first line that fits counts.

        @relation(SF-LAB-009, scope=function)"""
        repair = {p for r in self.open_repairs() for p in r["parts"] if p not in r["proved"]}
        busy = {t["part"] for t in self.running.values() if t["kind"] in ("work", "check")}
        states = {}
        for p in self.order:   # what a part depends on has its state before the part
            states[p] = ("set aside" if p in self.aside else
                         "in repair" if p in repair else
                         "waits" if not self.free(p, states) else
                         "in work" if p in busy else
                         "needs work" if self.version[p] is None else
                         {"passed": "finished", "failed": "needs work", None: "in doubt"}[self.proof(p)])
        return states

    # ---- the facts

    def add(self, fact):
        self.time += 1
        getattr(self, "on_" + fact["type"])(fact)
        for r in self.open_repairs():   # a part that is not in the project: a placeholder whose place was taken, or a package that the design dropped
            if all(p in r["proved"] or p in self.aside or p not in self.project for p in r["parts"]):
                r["status"] = "closed"
        self.forget_gone()
        self.parts = self.part_states()
        self.enter_steps()
        return self

    def enter_steps(self):
        """The step only goes on. The one way back is the owner's "design again as a whole".

        @relation(SF-LAB-010, scope=function)"""
        done = lambda *kinds: all(self.parts[p] in DONE for p in self.order if self.project[p]["kind"] in kinds)
        entered = [done("requirement"), done("requirement", "offer", "plan"), done("test"), bool(self.passed), bool(self.verified)]
        while self.step < 5 and entered[self.step]:
            self.step += 1

    def on_content(self, fact):
        """@relation(SF-LAB-011, scope=function)"""
        was, before, new = self.project, self.version, fact["parts"]
        gone = {p: dict(d, version=GONE, depends=[q for q in d["depends"] if q in new]) for p, d in was.items()
                if p not in new and before[p] is not None and p not in self.aside and d["kind"] in ("requirement", "offer", "test")}
        self.dropped -= {p for p in self.dropped if p in new and new[p].get("version") != before.get(p)}   # its text changed: it counts again
        self.set_parts({**new, **gone})
        self.made |= set(fact.get("made", []))

    def on_cut(self, fact):
        """@relation(SF-LAB-014, scope=function)"""
        ours = [p for p in self.order if self.project[p]["kind"] == "requirement" and self.version[p] != GONE and p not in self.aside]
        for r in self.reports.values():
            if r["status"] in OPEN + ("report",) and all(self.project[p]["kind"] == "requirement" for p in r["parts"] if p in self.project):
                r["status"] = "replaced"
                self.running = {i: t for i, t in self.running.items() if (t["kind"], t["target"]) != ("judge", r["id"])}
        for p in ours:
            self.void(p)
            self.failed.pop(f"part:{p}", None)
            self.repaired.pop(p, None)

    def held(self, r):
        """A report that waits for the next step, because the judges have agreed to enough repairs in this one.

        @relation(SF-LAB-013, scope=function)"""
        return r["status"] == "report" and self.step < STEPS.index("Build") and self.agreed.get(self.step, 0) >= REPAIRS

    def forget_gone(self):
        """A review has agreed that a part is gone, or nobody needs it."""
        repair = {p for r in self.open_repairs() for p in r["parts"]}
        old = [p for p in self.order if self.version[p] == GONE and (p in self.aside or p not in repair and self.proof(p) == "passed")]
        if old:
            self.project = {p: d for p, d in self.project.items() if p not in old}
            self.order = [p for p in self.order if p not in old]
            self.version = {p: self.version[p] for p in self.order}
            self.need = needed_by(self.project)
            self.find_aside()

    def on_report(self, fact):
        r = self.reports[fact["id"]] = {"id": fact["id"], "parts": list(fact["parts"]), "status": "owner" if fact["how"] == "owner" else "report",
                                        "rounds": [], "written": set(), "proved": set(), "more": None, "task": fact.get("task"), "begun": False}
        if fact["how"] in ("shown", "wish"):
            self.decide(r)

    def on_start(self, fact):
        if fact["kind"] == "author":
            self.reports[fact["target"]]["begun"] = True
        self.running[fact["task"]] = {"id": fact["task"], "kind": fact["kind"], "target": fact["target"], "part": fact["part"], "time": self.time,
                                      "version": dict(self.version), "whole": self.whole()}

    def on_assume(self, fact):
        self.assumed[fact["id"]] = fact["part"]

    def on_limit(self, fact):
        self.halted = True

    def on_release(self, fact):
        self.ended = True

    def on_reopen(self, fact):
        self.ended = False

    def on_lost(self, fact):
        """A dead worker is a failed round."""
        t = self.running.pop(fact["task"])
        if t["kind"] in ("author", "review"):
            self.round_failed(self.reports[t["target"]], t)
        else:
            self.count(t)

    def on_result(self, fact):
        t = self.running.pop(fact["task"])
        if t["part"] and t["part"] not in self.project:   # its place was taken by the parts it stood for
            return
        getattr(self, "end_" + t["kind"])(t, fact["outcome"], fact)

    # ---- the end of a task, by its kind

    def count(self, task, good=False):
        key = task_key(task["kind"], task["target"])
        if good:
            self.failed.pop(key, None)
        elif not self.blameless(task):
            self.failed.setdefault(key, []).append(task["id"])

    def blameless(self, task):
        """The maker of this round had found an error in another part, and it was one."""
        return any(r["task"] == task["id"] and r["status"] not in UNDECIDED + ("no error",) and task["part"] not in r["parts"] for r in self.reports.values())

    def prove(self, task, outcome):
        self.proofs[self.seen(task["part"], task["version"])] = (outcome, task["time"])
        if outcome == "passed":
            self.built.add(task["part"])

    def write(self, task, version):
        p = task["part"]
        self.version[p] = task["version"][p] = version
        if self.proof(p) == "failed":   # its maker worked on it again: it has to be checked again
            self.marks[p, version] = (self.time, None)

    def end_work(self, task, outcome, fact):
        p = task["part"]
        if p in self.aside:
            return
        if outcome == "failed":
            return self.count(task)
        if self.project[p]["kind"] == "package":   # its tests and those of its users have passed before the code was taken
            self.version[p] = task["version"][p] = fact["version"]
            self.prove(task, "passed")
            self.count(task, good=True)
        else:
            self.write(task, fact["version"])
            self.made.add(p)

    def end_check(self, task, outcome, fact):
        p = task["part"]
        if p in self.aside:
            return
        self.prove(task, outcome)
        if outcome == "passed":
            self.count(task, good=True)
            self.made.discard(p)
        elif p in self.made:   # a round of its maker has failed. A doubt that comes true is none
            self.count(task)

    def end_judge(self, task, outcome, fact):
        r = self.reports[task["target"]]
        self.count(task, good=True)
        if r["status"] == "report":
            if outcome == "error":
                self.agreed[self.step] = self.agreed.get(self.step, 0) + 1
                self.decide(r, fact.get("parts"))
            else:
                r["status"] = "owner" if outcome == "owner" else "no error"
        elif r["status"] == "more":
            r["status"] = "decided"
            if outcome == "error" and r["more"] in self.project and r["more"] not in self.aside:
                r["parts"].append(r["more"])
                self.void(r["more"])
            else:
                self.round_failed(r, task)

    def end_author(self, task, outcome, fact):
        r, p = self.reports[task["target"]], task["part"]
        if outcome == "written" and p not in self.aside:
            self.write(task, fact["version"])
            r["written"].add(p)
        elif r["status"] == "decided" and p not in self.aside:
            if outcome == "more":
                r["more"], r["status"] = fact["part"], "more"
            else:
                self.round_failed(r, task)

    def end_review(self, task, outcome, fact):
        r, p = self.reports[task["target"]], task["part"]
        if r["status"] != "decided" or p in self.aside:
            return
        self.prove(task, outcome)
        if outcome == "passed":
            r["proved"].add(p)
        else:
            self.round_failed(r, task)

    def end_whole(self, task, outcome, fact):
        self.count(task, good=True)
        if outcome == "failed":
            self.bad_checks += 1
            return
        self.bad_checks = 0
        if task["kind"] == "whole":
            self.passed.add(task["whole"])
        elif self.passed:   # none: the owner asked for a new design in the meantime
            self.verified.add(task["whole"])

    end_verify = end_whole

    def end_release(self, task, outcome, fact):
        self.count(task, good=outcome == "passed")

    # ---- repairs

    def void(self, part):
        if self.version.get(part) is not None:
            self.marks[part, self.version[part]] = (self.time, "failed")

    def decide(self, r, parts=None):
        """It is an error: the repair starts, and the old proofs of its parts count no longer.

        @relation(SF-LAB-011, scope=function)"""
        r["parts"] = [p for p in parts or r["parts"] if p in self.project and p not in self.aside]
        r["status"] = "decided"
        still = {p for o in self.open_repairs() if o is not r and not o["begun"] for p in o["parts"]}
        for p in r["parts"]:
            self.void(p)
            self.repaired[p] = self.repaired.get(p, 0) + (p not in still)   # a second error found before the repair of the first has begun says nothing about that repair
            if self.repaired[p] >= ROUNDS:
                r["status"] = "asked"
        if r["task"] and r["parts"]:
            self.forgive(r["task"], r["parts"])

    def forgive(self, task, wrong):
        """A round that failed because of an error in another part does not count.

        @relation(SF-LAB-011, scope=function)"""
        self.failed = {k: [t for t in ts if t != task or k in {f"part:{p}" for p in wrong}] for k, ts in self.failed.items()}
        for r in self.open_repairs():
            if task in r["rounds"] and not set(wrong) & set(r["parts"]):
                if r["status"] == "asked" and rounds(r) == ROUNDS:
                    r["status"] = "decided"
                r["rounds"].remove(task)

    def round_failed(self, r, task):
        if r["status"] != "decided":
            return
        r["written"] = set()
        if self.blameless(task):
            return
        r["rounds"].append(task["id"])
        if rounds(r) >= ROUNDS:
            r["status"] = "asked"

    # ---- answers and questions

    def on_answer(self, fact):
        about, _, which = fact["question"].partition(":")
        choice = fact["choice"]
        r = self.reports.get(int(which)) if about in ("repair", "report") else None
        if choice == "stop":
            self.ended = True
        elif about == "assumption":   # an answer that differs comes with a report of its own
            self.assumed.pop(int(which))
        elif about == "limit":
            self.halted, self.bad_checks = False, 0
        elif about == "report":
            if choice == "error":
                self.decide(r, fact.get("parts"))
            else:
                r["status"] = "no error"
        elif choice == "again":
            if r:
                r.update(status="decided", rounds=[])
            else:
                self.failed.pop(fact["question"])
        elif choice == "aside":
            self.set_aside(r["parts"] if r else [which])
        elif choice == "design":
            self.design_again(set(fact.get("reports", [])))

    def set_aside(self, parts):
        for p in parts:
            self.dropped |= self.need.get(p, set())
        self.find_aside()
        for r in self.reports.values():
            if r["status"] in OPEN + UNDECIDED and set(r["parts"]) <= self.aside:
                r["status"] = "set aside"
        self.assumed = {i: p for i, p in self.assumed.items() if p not in self.aside}

    def design_again(self, reports):
        """`reports`: errors in the old design that nobody has decided. The designer gets them, so their judges are not needed."""
        for i in reports:
            self.reports[i]["status"] = "replaced"
        self.running = {i: t for i, t in self.running.items() if not (t["kind"] == "judge" and t["target"] in reports)}
        again = {p for p in self.order if self.project[p]["kind"] == "offer"}
        for r in self.open_repairs():
            again |= set(r["parts"])
            r["status"] = "replaced"
        for p in again:   # also what is set aside: it can come back
            self.void(p)
        self.step, self.passed, self.verified, self.failed, self.agreed = 1, set(), set(), {}, {}

    def stopped(self):
        return self.halted or self.bad_checks >= CHECKS

    def questions(self):
        """What the owner is asked: {question: [choices]}.

        @relation(SF-LAB-011, scope=function)"""
        if self.ended:
            return {}
        out = {}

        def ask(question, parts):
            left = [p for p in parts if p in self.project]
            aside = left and all(self.need[p] for p in left) and not set(left) & set(self.plans)
            out[question] = ["again", "design"] + (["aside"] if aside else []) + ["stop"]

        for r in self.reports.values():
            if r["status"] == "asked":
                ask(f"repair:{r['id']}", r["parts"])
            if r["status"] == "owner":
                out[f"report:{r['id']}"] = ["error", "none"]
        for key, tasks in self.failed.items():
            about, _, which = key.partition(":")
            moot = about == "part" and (which in self.aside or which not in self.project) or \
                about == "judge" and self.reports[int(which)]["status"] not in ("report", "more")
            if len(tasks) >= ROUNDS and not moot:
                ask(key, [which] if about == "part" else [])
        for i in self.assumed:
            out[f"assumption:{i}"] = ["same", "differs"]
        if self.stopped():
            out["limit"] = ["again", "stop"]
        return out

    # ---- what may start

    def ready(self):
        """The tasks that may start now. Two tasks never work on one part or write one file.

        @relation(SF-LAB-010, scope=function)"""
        if self.ended or self.stopped():
            return []
        out, running = [], list(self.running.values())
        busy = {t["part"] for t in running if t["part"]}
        writing = {self.project[t["part"]]["file"] for t in running if t["kind"] in ("work", "author") and t["part"] in self.project}

        def may(kind, target, part=None):
            if len(self.failed.get(task_key(kind, target), ())) < ROUNDS and not any(t["kind"] == kind and t["target"] == target for t in running):
                out.append({"kind": kind, "target": target, "part": part})

        for p in self.order:
            if p not in busy and self.parts[p] == "in doubt":
                may("check", p, p)
            if p not in busy and self.parts[p] == "needs work" and self.project[p]["file"] not in writing:
                may("work", p, p)
        for r in self.reports.values():
            if r["status"] in ("report", "more") and not self.held(r):
                may("judge", r["id"])
            if r["status"] == "decided":
                p = self.next_part(r)
                if p in busy or not self.free(p, self.parts):
                    continue
                if p in r["written"]:
                    may("review", r["id"], p)
                elif self.project[p]["file"] not in writing:
                    may("author", r["id"], p)
        if self.complete():
            if self.whole() not in self.passed:
                may("whole", "whole")
            elif self.whole() not in self.verified:
                may("verify", "verify")
        return out

    def next_part(self, r):
        return next(p for p in self.order if p in r["parts"] and p not in r["proved"] and p not in self.aside)

    def complete(self):
        return all(s in DONE for s in self.parts.values()) and not any(r["status"] in OPEN + UNDECIDED for r in self.reports.values())

    def releasable(self):
        return self.complete() and self.whole() in self.passed and self.whole() in self.verified \
            and not self.questions() and not self.ended and not self.stopped()

    def view(self):
        return {"parts": dict(self.parts), "step": self.step, "start": self.ready(), "questions": self.questions(),
                "release": self.releasable(), "ended": self.ended}


def needed_by(project):
    """Part -> the requirements that need it: its own, those of its users, and for a package those of its offer."""
    need = {p: {p} if d["kind"] == "requirement" else set() for p, d in project.items()}
    users = {p: [] for p in project}
    for p, d in project.items():
        for q in d["depends"]:
            users[q].append(p)
        if d.get("offer") in users:   # who needs the offer needs the code behind it
            users[p].append(d["offer"])
    changed = True
    while changed:
        changed = False
        for p, d in project.items():
            if d["kind"] == "requirement":
                continue
            new = need[p].union({q for q in d["depends"] if project[q]["kind"] == "requirement"}, *(need[u] for u in users[p]))
            if new != need[p]:
                need[p], changed = new, True
    return need


def replay(project, record):
    s = State(project)
    for fact in record:
        s.add(fact)
    return s


def state(project, record):
    """@relation(SF-LAB-009, scope=function)"""
    return replay(project, record).view()

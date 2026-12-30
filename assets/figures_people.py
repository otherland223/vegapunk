"""Draws the two figures about people: assets/people.svg, a plan of core, teams and people, and assets/interview.svg, one project with an
interview over its whole time. python3 assets/figures_people.py writes them, each also as NAME-phone.svg. Colours and forms: figures.py."""
import random
from pathlib import Path

import figures as F

HERE = Path(__file__).resolve().parent
MADE = {}
BLUE = F.TEAM["software"]


class Plan(F.Fig):
    """The plan of a building: walls, a counter, a door, and people seen from above."""
    more = """
.lo{fill:none;stroke:#babdbf;stroke-width:2}.ao,.rail{fill:#babdbf}.oq{fill:#babdbf}
.fine{fill:{surface};stroke:{edge};stroke-width:1.5}.open{fill:none;stroke:{edge};stroke-width:1.5}.in{fill:{surface}}.tab{fill:{raised};stroke:{edge};stroke-width:1.5}
.card{fill:{surface};stroke:{quiet};stroke-width:1}.slip{fill:#f2f2ef}.st{fill:none;stroke:#1d1f21;stroke-width:1.5}
.t{font-size:11.2px;font-weight:650}.swing{fill:none;stroke:{quiet};stroke-width:1.5}.leaf{fill:none;stroke:{ink};stroke-width:3}
.bot{fill:{mark}}.ring{fill:{surface}}.is{fill:none;stroke:{signal};stroke-width:2;stroke-linecap:round;stroke-linejoin:round}.go{fill:none;stroke:{signal};stroke-width:3}"""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.size = (14, 22, 16, 12.5) if self.phone else (16, 26, 18, 14.5)

    def d(self, d, c):
        self.add(f'<path class="{c}" d="{d}"/>')

    def way(self, pts):
        """a line with a head at its end, on the dark core"""
        self.go(pts)
        self.out[-2] = self.out[-2].replace('class="a"', 'class="ao"')
        self.out[-1] = self.out[-1].replace('class="l"', 'class="lo"')

    def scale(self, x, y, s=30, h=26):
        """risk 1 to 4 and the line of the owner"""
        for k in range(4):
            self.rect(x + k * s + (6 if k > 1 else 0), y, s - 4, h, "card" if k < 2 else "you")
            self.text(x + k * s + (6 if k > 1 else 0) + s / 2 - 2, y + h / 2 + 5, k + 1, "s b m" + (" y" if k > 1 else ""))
        self.d(f"M{x + 2 * s + 1:g},{y - 18:g} V{y + h + 7:g}", "lr")
        self.text(x, y - 7, "risk", "s q")
        self.text(x + 2 * s + 7, y - 7, "your line", "s r")

    def cards(self, x, y, w, h, step, rows):
        for k, t in enumerate(rows):
            self.rect(x, y + k * step, w, h, "card")
            self.d(f"M{x + 8:g},{y + k * step + h / 2:g} l4,4 l8,-9", "i")
            self.text(x + 27, y + k * step + h / 2 + 5, t, "s")

    def slips(self, x, y, n=3, step=30):
        """confirmed cards on their way back"""
        for k in range(n):
            self.rect(x + k * step, y - 8, 22, 16, "slip")
            self.d(f"M{x + k * step + 6:g},{y:g} l3.500,3.500 l6,-7", "st")

    def seen_from_above(self, x, y, c, turn=0, k=1.0, chair=False):
        """Somebody at a table at their left hand side: shoulders, two arms, a head. A human is round, an AI has corners."""
        r, body = (13, "you") if c == "man" else (0, "bot")
        self.add(f'<g transform="translate({x:g},{y:g}) rotate({turn}) scale({k:g})">')
        if chair:
            self.d("M22,-24 V24", "i")
        for y0 in (-36, 25):
            self.add(f'<rect class="{body}" x="-27" y="{y0}" width="34" height="11" rx="{r and 5.5}"/>')
        self.add(f'<rect class="{body}" x="-11" y="-42" width="26" height="84" rx="{r}"/>')
        if c == "man":
            self.add('<circle class="ring" cx="-7" cy="0" r="18.5"/><circle class="you" cx="-7" cy="0" r="15.5"/>')
        else:
            self.add('<rect class="bot" x="-25" y="-21" width="36" height="42"/><rect class="ring" x="-21" y="-17" width="28" height="34"/><path class="bot" d="M-16,-10.500 h6 v6 h-6 Z M-16,4.500 h6 v6 h-6 Z"/>')
        self.add("</g>")

    def door(self, x, x2, y, r):
        """an opening in the wall from x to x2, with the door open into the room"""
        self.rect(x - 1, y, x2 - x + 1, r, "in")
        self.d(f"M{x - r:g},{y:g} A{r:g},{r:g} 0 0 0 {x:g},{y + r:g}", "swing")
        self.d(f"M{x:g},{y + 1.5:g} H{x - r:g}", "leaf")

    def crew(self, x, y, w, h, plate, team, name):
        """a team: a name plate with one plug to the right, and below it what it wants to know"""
        r, m, p = x + w, y + plate / 2, 11
        self.d(f"M{r + 4},{m - p - 4} H{r + 20} V{m + p + 4} H{r + 4} Z", "ground")
        shape = f"M{x},{y} H{r} V{m - p} H{r + 16} V{m + p} H{r} V{y + plate} H{x} Z"
        if team:
            self.rect(x + .75, y + plate, w - 1.5, h - plate - .75, "fine")
            self.add(f'<path fill="{F.TEAM[team]}" d="{shape}"/>')
            self.sign(team, x + 14, m - 9, "iw", .75)
            self.text(x + 42, m + 6, name, "h w")
        else:
            self.d(f"M{x},{y + plate} V{y + h} H{r} V{y + plate}", "open dash")
            self.d(shape, "open dash")
            self.text(x + 14, m + 6, name, "h")


class Score(F.Fig):
    """One project from left to right, with a line for each thing that the core does."""
    more = """
.ask{fill:{surface};stroke:{signal};stroke-width:{thick}}.tint{fill:{tint}}.pick{fill:none;stroke:{signal};stroke-width:1.5}
.tr{fill:{oncore}}.trs{fill:{coresignal}}.hol{fill:none;stroke:{oncore};stroke-width:2}.ln{fill:none;stroke:{oncore};stroke-width:2}
.lc{fill:none;stroke:{coresignal};stroke-width:2}.ac,.rc{fill:{coresignal}}.trk{fill:none;stroke:{mark};stroke-width:3}.idle{fill:{ground};stroke:{edge};stroke-width:1.5}.card{fill:{surface};stroke:{edge};stroke-width:1.5}
.talk{fill:{raised}}.ip{fill:none;stroke:{signal};stroke-width:2;stroke-linecap:round;stroke-linejoin:round}"""


def path(f, d, c):
    f.add(f'<path class="{c}" d="{d}"/>')


def head(f, x, y, d, c="ar"):
    """An arrow head with its tip at x, y: u, d, l, r."""
    a, b = 11, 6
    q = {"u": f"L{x-b:g},{y+a:g} H{x+b:g}", "d": f"L{x-b:g},{y-a:g} H{x+b:g}", "l": f"L{x+a:g},{y-b:g} V{y+b:g}", "r": f"L{x-a:g},{y-b:g} V{y+b:g}"}[d]
    path(f, f"M{x:g},{y:g} {q} Z", c)


def tick(f, x, y, c="i"):
    path(f, f"M{x:g},{y:g} l4,4 l7,-9", c)


# ---------------------------------------------------------------- the plan: the core is a thick wall with a counter and a room in it
SERVE = [("run", "runs", "agents"), ("guard", "guards tools", "and files"), ("check", "runs the", "checks"), ("record", "records", "everything"), ("cost", "counts", "costs")]
ASKS = [("software", "Software", ["Which old devices", "still need TLS 1.2?"]), ("discovery", "Discovery", ["How do labs share", "a microscope today?"]), ("research", "Research", ["What does this sensor", "really measure?"]),
        ("experiments", "Experiments", ["Is this task like", "the real work?"]), (None, "Your own", ["What does no", "document say?"])]
CARDS = ["decision and why", "warning", "open point"]


def person(f, x, y, w, h, name):
    f.rect(x, y, w, h, "room")
    f.sign("you", x + 14, y + 14, "is", .9)
    f.text(x + 44, y + 31, name, "h")


def plan(f):
    # the core is a wall through the whole picture
    f.rect(224, 0, 520, f.h, "core")
    for x, a, d, b, c in [(24, "Teams", 90, ["work alone,", "ask experts"], ""), (268, "Core", 76, ["stands between,", "the same for every team"], "o"), (792, "People", 98, ["answer", "or step in"], "")]:
        f.text(x, 47, a, "x " + c)
        f.lines(x + d, 31, 18, b, "s " + ("oq" if c else "q"))
    # five teams of the same size, each with a question that only a person can answer, all on one rail
    for k, (t, n, ask) in enumerate(ASKS):
        y = 76 + k * 124
        f.crew(24, y, 192, 104, 38, t, n)
        f.lines(38, y + 62, 20, ask, "s")
        f.rect(236, y + 17.5, 12, 3, "rail")
    f.rect(246, 93.5, 6, 499, "rail")
    f.text(268, 101, "Every team can", "h o")
    # result, straight through the wall
    f.text(268, 128, "report a result", "b o s")
    f.d("M252,137 H744", "lo")
    f.go([(744, 137), (790, 137)])
    # decision: a counter in the wall. The human stays outside
    f.rect(412, 166, 308, 112, "in")
    f.text(430, 200, "Decision", "x")
    f.text(430, 223, "pick one choice", "s")
    f.text(430, 265, "a team without AI judges: you decide all", "s q")
    f.scale(568, 196)
    f.text(596, 239, "AI", "s m")
    f.text(662, 239, "you", "s m r")
    f.rect(712, 178, 40, 88, "tab")
    f.seen_from_above(770, 222, "man", k=.74)
    f.way([(252, 204), (410, 204)])
    f.text(268, 194, "ask for a decision", "b o s")
    f.way([(412, 248), (254, 248)])
    f.text(268, 238, "the answer", "s oq")
    # interview: a room with a door. The human comes in
    f.rect(412, 310, 308, 250, "in")
    f.text(430, 344, "Interview", "x")
    f.text(430, 367, "a talk in the browser", "s")
    f.door(720, 744, 326, 44)
    f.rect(476, 392, 166, 122, "tab")
    f.cards(484, 400, 150, 30, 38, CARDS)
    f.seen_from_above(451, 453, "bot", 180)
    f.seen_from_above(668, 453, "man", chair=True)
    f.d("M792,350 H668 V394", "go")
    f.d("M668,404 l-8,-13 h16 Z", "you")
    f.text(430, 543, "AI interviewer, knows the project", "s q")
    f.text(702, 543, "expert", "s r e")
    f.way([(252, 380), (410, 380)])
    f.text(268, 370, "invite an expert", "b o s")
    f.lines(268, 402, 19, ["with the reason", "and what it knows"], "s oq")
    f.way([(412, 480), (254, 480)])
    f.slips(292, 480)
    f.text(268, 463, "confirmed cards", "s oq")
    # people
    person(f, 792, 76, 164, 202, "You")
    f.text(806, 142, "get the result", "b")
    f.text(806, 169, "give the charter", "b")
    f.text(806, 188, "and can always stop", "s q")
    f.go([(792, 164), (746, 164)])
    f.text(806, 227, "answer", "b")
    f.text(806, 246, "with one click", "s q")
    f.go([(920, 279), (920, 308)])
    f.text(908, 298, "you list who", "s q e")
    person(f, 792, 310, 164, 214, "Expert")
    f.text(806, 376, "or you yourself", "b")
    f.lines(806, 396, 19, ["talks in writing,", "can stop and return"], "s q")
    f.text(806, 448, "confirms", "b")
    f.lines(806, 468, 19, ["or edits each card,", "one by one"], "s q")
    f.text(792, 594, "Outside", "h")
    for y, a, b in [(610, "AI model", ""), (654, "Web", "some teams")]:
        f.rect(792, y, 164, 34, "open dash")
        f.text(806, y + 23, a, "b")
        f.text(942, y + 23, b, "s q e")
        f.go([(746, y + 17), (790, y + 17)], both=True)
    # services
    for k, (g, a, b) in enumerate(SERVE):
        x = (268, 350, 462, 552, 654)[k]
        f.sign(g, x, 602, "io")
        f.text(x, 648, a, "s o")
        f.text(x, 667, b, "s o")


NAMES = {"software": "Software", "discovery": "Discovery", "research": "Research", "experiments": "Experiments", None: "Your own"}


def small_teams(f, y, order):
    """name plates with the plug down. The longest name gets the widest plate"""
    x = 12
    for t in order:
        w = 83 if t == "experiments" else 66.5
        m, shape = x + w / 2, f"M{x:g},{y} h{w} v46 h{-(w / 2 - 10):g} v14 h-20 v-14 h{-(w / 2 - 10):g} Z"
        f.rect(m - 14, y + 50, 28, 14, "ground")
        if t:
            f.add(f'<path fill="{F.TEAM[t]}" d="{shape}"/>')
            f.sign(t, m - 9, y + 6, "iw", .75)
        else:
            f.d(shape, "open dash")
        f.text(m, y + (39 if t else 28), NAMES[t], "t m" + (" w" if t else ""))
        f.rect(m - 1.5, y + 60, 3, 12, "rail")
        x += w + 4.25


def services_phone(f, x1, x2, y):
    for k, (g, a) in enumerate([("run", "runs agents"), ("guard", "guards tools and files"), ("check", "runs the checks"), ("ask", "asks people"), ("cost", "counts costs"), ("record", "records all in a ledger")]):
        x, yy = (x1, x2)[k % 2], y + k // 2 * 29
        f.sign(g, x, yy, "ir" if g == "ask" else "io", .75)
        f.text(x + 25, yy + 14, a, "s o")


def outside_phone(f, y):
    f.text(12, y + 22, "Outside", "b")
    for x, w, a, b in [(84, 106, "AI model", ""), (202, 176, "Web", "for some teams")]:
        f.rect(x, y, w, 34, "open dash")
        f.text(x + 12, y + 22, a, "b s")
        f.text(x + w - 12, y + 22, b, "s q e")
        f.go([(x + 30, y - 30), (x + 30, y - 2)], both=True)


def person_phone(f, y, h, name):
    f.rect(288, y, 90, h, "room")
    f.sign("you", 297, y + 10, "is", .75)
    f.text(321, y + 24, name, "b")


def plan_phone(f):
    f.text(12, 32, "Teams", "x")
    f.text(92, 32, "work alone, ask experts", "q")
    f.rect(12, 98, 366, 684, "core")
    small_teams(f, 48, ["software", "discovery", "research", "experiments", None])
    f.rect(43.75, 118, 301, 5, "rail")
    f.rect(35, 118, 5, 544, "rail")
    f.rect(35, 118, 12, 5, "rail")
    f.text(64, 158, "Core", "x o")
    f.text(122, 158, "the same for every team", "s oq")
    services_phone(f, 64, 210, 174)
    # the people stand in a yard that the core surrounds
    f.rect(252, 274, 126, 509, "ground")
    f.text(64, 280, "every team can ask", "s b o")
    f.rect(64, 291, 176, 136, "in")
    f.text(76, 317, "Decision", "x")
    f.text(76, 335, "pick one choice", "s")
    f.scale(76, 367)
    f.text(76, 416, "1, 2: AI judges, if any", "s q")
    f.rect(231, 334, 27, 80, "tab")
    f.seen_from_above(273, 374, "man", k=.6)
    f.way([(40, 340), (62, 340)])
    f.way([(64, 390), (42, 390)])
    # interview
    f.text(64, 464, "every team can invite", "s b o")
    f.text(64, 481, "an expert, with the reason", "s oq")
    f.rect(64, 494, 176, 252, "in")
    f.text(76, 521, "Interview", "x")
    f.text(76, 539, "a talk in the", "s")
    f.text(76, 555, "browser", "s")
    f.door(240, 252, 508, 32)
    f.seen_from_above(198, 587, "man", 270, .62)
    f.d("M288,524 H198 V563", "go")
    f.d("M198,575 l-7,-12 h14 Z", "you")
    f.text(76, 594, "expert", "s r")
    f.rect(76, 607, 152, 91, "tab")
    f.cards(82, 613, 140, 23, 28, CARDS)
    f.seen_from_above(198, 714, "bot", 90, .62)
    f.text(76, 717, "AI, knows", "s q")
    f.text(76, 733, "the project", "s q")
    f.way([(40, 540), (62, 540)])
    f.way([(64, 659), (42, 659)])
    f.text(64, 767, "only confirmed cards go back", "s b o")
    # people
    f.text(288, 295, "People", "h")
    person_phone(f, 306, 132, "You")
    f.lines(298, 352, 17, ["answer with", "one click"], "s")
    f.lines(298, 396, 17, ["set the goal,", "can stop"], "s q")
    f.go([(333, 439), (333, 492)])
    f.lines(323, 462, 15, ["list", "who"], "s q e")
    person_phone(f, 494, 180, "Expert")
    f.text(298, 541, "or you", "s b")
    f.lines(298, 566, 17, ["talks in", "writing"], "s q")
    f.lines(298, 610, 17, ["confirms or", "edits each", "card"], "s q")
    outside_phone(f, 814)


# ---------------------------------------------------------------- one project over its whole time
def talk(f, x, y, w, rows, right, step=18):
    """One turn of the conversation: the interviewer left, the expert right."""
    h = 12 + step * len(rows)
    path(f, f"M{x:g},{y:g} h{w:g} v{h + (7 if right else 0):g} " + (f"l-9,-7 H{x:g} Z" if right else f"H{x+9:g} l-9,7 Z"), "tint" if right else "talk")
    for k, s in enumerate(rows):
        f.text(x + 9, y + step + 2 + step * k, s, "s")
    return h


def cards(f, x, y, w, names, down=False):
    for k, (n, yes) in enumerate(names):
        a, b = (x, y + 34 * k) if down else (x + (w + 6) * k, y)
        f.rect(a, b, w, 28, "card" if yes else "idle dash")
        if yes:
            tick(f, a + 5, b + 14)
        f.text(a + (21 if yes else 9), b + 19, n, "s" if yes else "s q")


def leg(f, x, a, m, b, way):
    """A signal line from the room of a person at a, over the edge of the core at m, to its row at b. u: up, d: down, b: both."""
    path(f, f"M{x},{a + (11 if way != 'd' else 0)} V{m}", "lr")
    path(f, f"M{x},{m} V{b - (9 if way != 'u' else 0)}", "lc")
    if way != "d":
        head(f, x, a + 2, "u")
    if way != "u":
        head(f, x, b, "d", "ac")


def choices(f, x, y, w, n=3, step=24):
    for k in range(n):
        on = k == 1
        f.rect(x, y + step * k, w, step - 6, "you" if on else "pick")
        if on:
            tick(f, x + w / 2 - 5, y + step * k + step / 2 - 2, "iy")


def plug_up(f, x, y, w, h, at, k=1):
    """The plate of the team, with the plug in its upper edge."""
    p = [(at + a * k, 2 * y - b) for a, b in f.plug(at, y, "down")] if False else [(a, 2 * y - b) for a, b in f.plug(at, y, "down")]
    f.poly([(a, 2 * y - b) for a, b in f.plug(at, y, "down", 5)], "ground")
    edge = [(x, y), (p[0][0], y)] + p[1:-1] + [(p[-1][0], y), (x + w, y), (x + w, y + h), (x, y + h)]
    f.poly(edge, fill=BLUE)
    f.poly(edge, "wall")


ROWS = [("ask", "asks people"), ("run", "runs agents"), ("guard", "guards tools and files"), ("check", "runs the checks"), ("record", "records everything"), ("cost", "counts costs")]


def traces(f, x0, x1, ys, ends, span, click, judge, k=1.0):
    """The six voices of the core over the whole time. ys: the middle of each row."""
    r = random.Random(4)
    ask, run, guard, check, rec, cost = ys
    path(f, f"M{x0},{ask} H{judge-8} M{judge+8},{ask} H{span[0]} M{span[1]},{ask} H{click-5} M{click+5},{ask} H{x1}", "orule")
    f.rect(span[0], ask - 9, span[1] - span[0], 18, "trs")
    f.rect(click - 4, ask - 9, 8, 18, "trs")
    f.rect(judge - 7, ask - 7, 14, 14, "hol")
    x = x0
    while x < x1 - 6:
        w = min(r.choice([10, 16, 22, 30, 40]) * k, x1 - x)
        f.rect(round(x, 1), run - 6, round(w, 1), 12, "tr")
        x += w + 5 * k
    path(f, f"M{x0},{guard} H{x1}", "ln")
    a = x0
    for e in ends:
        n = max(1, round((e - a) / (52 * k)))
        for j in range(1, n + 1):
            c = a + (e - a) * j / n - 11
            f.rect(round(c - 7, 1), check - 7, 14, 14, "hol")
            path(f, f"M{c-3.5:.1f},{check} l3,3 l5,-6", "ln")
        a = e
    d, x = [], x0 + 1
    while x < x1:
        d.append(f"M{x:.1f},{rec-7} v14")
        x += r.choice([5, 5, 7, 9, 14]) * k
    path(f, " ".join(d), "ln")
    x, y, d = x0, cost + 11, f"M{x0},{cost+11}"
    n = 18 if k == 1 else 12
    for j in range(n):
        d += f" H{x0 + (x1-x0)*(j+1)/n:.1f}" + (f" V{cost+11-22*(j+1)/(n-1):.1f}" if j < n - 1 else "")
    path(f, d, "ln")


def score_wide(f):
    X = [240, 364, 668, 732, 816, 878, 956]
    f.text(24, 46, "Every team works alone. It needs people for two reasons.", "x")
    # people
    f.text(24, 112, "People", "x")
    f.lines(24, 138, 20, ["you, and the experts", "on your list. You can", "also stop the work."], "q")
    f.sign("you", 244, 196, "ip")
    f.lines(244, 240, 20, ["You give", "the charter"], "b")
    f.go([(256, 268), (256, 290)], "lr")
    f.sign("you", 922, 196, "ip")
    f.lines(946, 240, 20, ["You get", "the result"], "b e")
    f.go([(934, 290), (934, 268)], "lr")
    # the slab
    f.rect(24, 292, 932, 292, "core")
    f.text(40, 326, "Core", "x o")
    f.text(40, 350, "the same for every team", "oq")
    ys = [378 + 36 * k for k in range(6)]
    ys = [380, 414, 446, 478, 510, 542]
    for y, (s, t) in zip(ys, ROWS):
        f.sign(s, 40, y - 9, "ir" if s == "ask" else "io", .75)
        f.text(66, y + 6, t, "b " + ("rc" if s == "ask" else "o"))
    traces(f, 256, 940, ys, X[1:-1] + [945], (388, 624), 776, 306)
    f.text(256, 573, "One bar is one run, one stroke is one entry in the ledger. An example, not to scale.", "s oq")
    # interview
    leg(f, 388, 268, 292, 371, "u")
    leg(f, 624, 268, 292, 371, "d")
    f.lines(398, 316, 19, ["why, and", "what it knows", "already"], "s o")
    f.lines(614, 316, 19, ["only", "confirmed", "cards"], "s o e")
    f.rect(372, 64, 288, 204, "ask")
    f.rect(372, 64, 288, 34, "you")
    f.text(384, 87, "Knowledge: an interview", "h y")
    f.text(384, 120, "AI interviewer, knows the project", "s q")
    talk(f, 384, 128, 180, ["Which versions of TLS?"], False)
    f.text(648, 178, "the expert whom the team invited", "s q e")
    talk(f, 440, 186, 208, ["Only 1.3. We run both ends."], True)
    cards(f, 384, 229, 84, [("decision", 1), ("warning", 1), ("not yet", 0)])
    # decision
    f.rect(692, 122, 168, 146, "ask")
    f.rect(692, 122, 168, 34, "you")
    f.text(704, 145, "Decision: a click", "h y")
    f.text(704, 178, "choose one answer", "s q")
    choices(f, 704, 188, 144)
    leg(f, 776, 268, 292, 371, "b")
    f.lines(786, 324, 20, ["risk above", "your line: you"], "s o")
    f.lines(272, 324, 20, ["risk up to your", "line: AI judges"], "s o")
    # team
    plug_up(f, 24, 584, 216, 140, 132)
    f.sign("software", 40, 604, "iw", .75)
    f.text(68, 620, "Software team", "h w")
    f.lines(40, 654, 20, ["brings its stages, roles,", "prompts, checks, limits"], "s w")
    f.text(40, 706, "talks only to the core", "b w")
    for (x, y), n in zip(zip(X, X[1:]), [s[0] for s in F.STAGES]):
        f.rect(x, 628, y - x, 96, "room")
        f.text(x + 8, 652, n, "b")
    path(f, "M256,706 H940", "trk")
    f.rect(388, 660, 236, 23, "idle dash")
    f.text(506, 676, "crypto module waits", "s m")
    f.text(506, 700, "other work goes on", "s m")
    f.go([(388, 626), (388, 587)])
    f.text(398, 612, "invites an expert", "s")
    f.go([(624, 587), (624, 626)])
    f.text(614, 612, "cards", "s e")
    f.go([(776, 626), (776, 587)], both=True)
    f.text(766, 612, "asks for a decision", "s e")
    f.go([(934, 626), (934, 587)])
    f.text(924, 612, "reports the result", "s e")
    f.text(24, 749, "One example. Every other team asks people in the same way.", "s q")
    f.text(956, 749, "Outside: the AI model, the web for some teams", "s q e")


def score_phone(f):
    f.lines(12, 34, 24, ["Every team works alone.", "It needs people for two reasons."], "h")
    X = [12, 86, 236, 264, 310, 338, 378]
    f.sign("you", 12, 82, "ip")
    f.lines(46, 94, 18, ["You give", "the charter"], "b")
    f.go([(24, 114), (24, 462)], "lr")
    f.rect(196, 78, 182, 112, "ask")
    f.rect(196, 78, 182, 30, "you")
    f.text(206, 99, "Decision", "h y")
    f.text(368, 98, "one click", "s y e")
    choices(f, 206, 120, 162, 3, 22)
    f.rect(42, 210, 220, 236, "ask")
    f.rect(42, 210, 220, 30, "you")
    f.text(52, 231, "Interview", "h y")
    f.text(252, 230, "knowledge", "s y e")
    f.text(52, 260, "AI interviewer, knows the project", "s q")
    talk(f, 52, 268, 158, ["Which versions of TLS?"], False, 16)
    f.text(252, 318, "the expert whom the team invited", "s q e")
    talk(f, 64, 326, 188, ["Only 1.3. We run both ends."], True, 16)
    cards(f, 52, 370, 97, [("decision", 1), ("warning", 1)])
    f.lines(52, 424, 17, ["The expert confirms short cards."], "s q")
    f.sign("you", 350, 214, "ip")
    f.lines(378, 256, 18, ["You get", "the result"], "b e")
    f.go([(362, 462), (362, 284)], "lr")
    # the core
    f.rect(12, 464, 366, 420, "core")
    ys = [574 + 46 * k for k in range(6)]
    for y, (s, t) in zip(ys, ROWS):
        f.text(24, y - 17, t, "s b " + ("rc" if s == "ask" else "o"))
    traces(f, 24, 366, ys, X[1:-1] + [370], (110, 222), 282, 52, .62)
    leg(f, 110, 446, 464, ys[0] - 9, "u")
    leg(f, 222, 446, 464, ys[0] - 9, "d")
    leg(f, 282, 190, 464, ys[0] - 9, "b")
    f.lines(24, 488, 17, ["risk up to", "your line:", "AI judges"], "s o")
    f.lines(212, 488, 17, ["only", "confirmed", "cards"], "s o e")
    f.lines(292, 488, 17, ["risk above", "your line:", "you"], "s o")
    f.add(f'<path class="orule" d="M24,832 H366"/>')
    f.text(24, 864, "Core", "x o")
    f.text(92, 863, "the same for every team", "oq")
    # the team
    for x in (110, 362):
        f.go([(x, 926), (x, 887)])
    f.go([(222, 887), (222, 926)])
    f.go([(282, 926), (282, 887)], both=True)
    f.text(120, 911, "asks", "s")
    f.text(212, 911, "cards", "s e")
    f.text(292, 911, "asks", "s")
    for k in range(6):
        f.rect(X[k], 928, X[k + 1] - X[k], 72, "room")
        f.text(X[k] + 7, 949, str(k + 1), "b")
    f.rect(110, 936, 112, 24, "idle dash")
    f.text(166, 953, "module waits", "s m")
    f.text(166, 978, "other work goes on", "s m")
    path(f, "M24,987 H366", "trk")
    f.add(f'<rect x="12" y="1000" width="366" height="122" fill="{BLUE}"/>')
    f.rect(12, 1000, 366, 122, "wall")
    f.sign("software", 24, 1012, "iw", .75)
    f.text(50, 1027, "Software team", "h w")
    f.lines(24, 1052, 18, ["1 requirements, 2 design, 3 tests, 4 build,", "5 verify, 6 release. Brings its stages, roles,", "prompts, checks and limits. Asks only the core:", "for a decision or an interview. Reports a result."], "s w")
    f.lines(12, 1146, 18, ["One bar is one run, one stroke one entry in the", "ledger. One example, not to scale. Every other team", "asks people in the same way. Outside: the AI model, the web for", "some teams."], "s q")


def make(kind, name, title, desc, wide, phone, draw, draw_phone):
    for end, w, h, d in (("", 980, wide, draw), ("-phone", 390, phone, draw_phone)):
        f = MADE[name + end] = kind(name + end, w, h, title, desc, bool(end))
        F.MADE.pop(name + end)
        d(f)


make(Plan, "people", "Teams, core and people", "A plan of a building. On the left are five teams of the same size: software, discovery, research, experiments and your own. They work alone, and one line connects them all with the core. Every team can report a result, ask for a decision and invite an expert. Each has an example of a question for an expert, for research: what does this sensor really measure? In the middle stands the core as a thick wall. On the right are the people. "
     "The wall has two openings. The first is a counter for a decision: the owner stands outside and answers a question with one click. The owner sets a line on the risk from 1 to 4. AI judges may answer up to it, if the team has them. "
     "The second is a door to a room for an interview, where both sit at a table: an AI interviewer that knows the project talks with an expert whom the team invited from the owner's list, or with the owner. "
     "Only confirmed cards go back to the team: decisions with reasons, warnings, open points. The work that needs the answer waits, other work goes on.", 704, 860, plan, plan_phone)
make(Score, "interview", "One project with an interview", "An example: a software project from left to right. Every other team asks people in the same way. You give a charter. In design the team lacks knowledge about a crypto module and invites a TLS expert from your list. The expert talks with an AI interviewer and confirms short cards. "
     "Only these go back. The crypto module waits, other work goes on. In build the team asks for a decision, which you answer with one click. AI judges answer questions up to your line. "
     "Six lines show what the core does all the time: it asks people, runs agents, guards tools and files, runs the checks, records everything and counts costs.", 760, 1216, score_wide, score_phone)

if __name__ == "__main__":
    for name, fig in MADE.items():
        (HERE / f"{name}.svg").write_text(fig.svg())

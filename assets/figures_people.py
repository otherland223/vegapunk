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
.lo{fill:none;stroke:#babdbf;stroke-width:2}.ao{fill:#babdbf}.oq{fill:#babdbf}
.tab{fill:{raised};stroke:{edge};stroke-width:{thick}}.card{fill:{surface};stroke:{quiet};stroke-width:1.5}
.t{font-size:11.2px;font-weight:650}
.thin{fill:none;stroke:{quiet};stroke-width:1.5}.bot{fill:{mark}}.face{fill:{surface}}.gap{fill:{surface}}"""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.size = (14, 22, 16, 12.5) if self.phone else (16, 26, 18, 14.5)

    def way(self, pts, c="lo"):
        """a line with a head at its end, also for the dark core"""
        self.go(pts, "lr" if c == "lr" else "l")
        if c == "lo":
            self.out[-2] = self.out[-2].replace('class="a"', 'class="ao"')
            self.out[-1] = self.out[-1].replace('class="l"', 'class="lo"')

    def scale(self, x, y, s=30, h=26, small="s"):
        """risk 1 to 4 and the line of the owner"""
        for k in range(4):
            self.rect(x + k * s + (6 if k > 1 else 0), y, s - 4, h, "card" if k < 2 else "you")
            self.text(x + k * s + (6 if k > 1 else 0) + s / 2 - 2, y + h / 2 + 5, k + 1, "s b m" + (" y" if k > 1 else ""))
        self.add(f'<path class="lr" d="M{x + 2 * s + 1:g},{y - 18:g} V{y + h + 7:g}"/>')
        self.text(x, y - 7, "risk", "s q")
        self.text(x + 2 * s + 7, y - 7, "your line", "s r")

    def cards(self, x, y, w, h, step, rows):
        for k, t in enumerate(rows):
            self.rect(x, y + k * step, w, h, "card")
            self.add(f'<path class="i" d="M{x + 10:g},{y + k * step + h / 2:g} l4,4 l8,-9"/>')
            self.text(x + 30, y + k * step + h / 2 + 5, t, "s")

    def seen_from_above(self, x, y, c, turn=0):
        self.add(f'<g transform="translate({x:g},{y:g}) rotate({turn})">')
        if c == "bot":
            self.rect(-13, -26, 26, 52, "bot")
            self.rect(4, -19, 4, 38, "face")
        else:
            self.add('<path class="i" d="M20,-18 V18"/><rect class="you" x="-7" y="-31" width="21" height="62" rx="9"/><circle class="face" cx="-1" cy="0" r="14.5"/><circle class="you" cx="-1" cy="0" r="11.5"/>')
        self.add("</g>")

    def door(self, x, y, r):
        """an opening in a right wall, with the swing of the door"""
        self.add(f'<path class="gap" d="M{x - 3:g},{y:g} h6 v{r:g} h-6 Z"/><path class="wall" d="M{x:g},{y:g} h{-r:g}"/><path class="thin" d="M{x - r:g},{y:g} A{r:g},{r:g} 0 0 0 {x:g},{y + r:g}"/>')

    def plate(self, x, y, w, h, team, name, side="right"):
        dash = team is None
        self.socket(x + w if side == "right" else x + w / 2, y + h / 2 if side == "right" else y + h, side)
        self.team(x, y, w, 0, h, team, name, side, dash=dash)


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
SERVE = [("run", "runs agents", ""), ("guard", "guards tools", "and files"), ("check", "runs the", "checks"), ("record", "records all", "in one ledger"), ("cost", "counts costs", "")]
OTHERS = [("discovery", "Discovery"), ("research", "Research"), ("experiments", "Experiments"), (None, "Your own")]
CARDS = ["decision, with reason", "warning", "open point"]


def person(f, x, y, w, h, plate, name):
    """a room with a name plate in the signal colour: here is a human"""
    f.rect(x, y, w, h, "room")
    f.rect(x - 1, y - 1, w + 2, plate + 1, "you")
    f.sign("you", x + 14, y + plate / 2 - 11, "iy", .9)
    f.text(x + 46, y + plate / 2 + 6, name, "h y")


def plan(f):
    for x, a, b, d in [(24, "Teams", "work alone", 92), (224, "Core", "stands between, the same for every team", 70), (784, "People", "step in", 96)]:
        f.text(x, 44, a, "x")
        f.text(x + d, 44, b, "q")
    f.rect(224, 64, 520, 616, "core")
    f.rect(222, 506, 7, 176, "ground")
    # the example team, opened
    f.plate(24, 64, 192, 44, "software", "Software")
    f.rect(24, 108, 192, 388, "room")
    f.text(40, 136, "its own", "s q")
    f.lines(40, 156, 20, ["stages, roles, prompts,", "checks, limits"], "s")
    f.rect(40, 196, 160, 64, "card")
    f.text(54, 222, "Other work", "b")
    f.text(54, 244, "goes on", "s q")
    f.rect(40, 332, 160, 148, "card")
    f.text(54, 360, "Crypto module", "b")
    f.lines(54, 382, 20, ["needs a TLS expert"], "s q")
    f.lines(54, 448, 20, ["waits for", "the answer"], "s b")
    for k, (t, n) in enumerate(OTHERS):
        f.plate(24, 512 + k * 44, 192, 36, t, n)
    # result, straight through
    f.text(244, 113, "reports a result", "b o s")
    f.add('<path class="lo" d="M224,121 H744"/>')
    f.way([(744, 121), (784, 121)], "lr")
    # decision
    f.sign("ask", 412, 131, "ir")
    f.text(446, 149, "asks people", "h o")
    f.rect(412, 164, 332, 110, "room")
    f.text(432, 198, "Decision", "x")
    f.text(432, 221, "a question with choices", "s")
    f.text(432, 258, "AI judges: software team only", "s q")
    f.scale(598, 196)
    f.text(626, 240, "AI", "s m")
    f.text(692, 240, "you", "s m r")
    f.rect(734, 176, 20, 86, "tab")
    f.way([(224, 200), (410, 200)])
    f.text(244, 190, "asks for a decision", "b o s")
    f.way([(412, 242), (226, 242)])
    f.text(244, 232, "gets the answer", "s oq")
    # interview
    f.rect(412, 294, 332, 262, "room")
    f.text(432, 328, "Interview", "x")
    f.text(432, 351, "a conversation in the browser", "s")
    f.rect(488, 372, 188, 136, "tab")
    f.cards(498, 382, 168, 34, 41, CARDS)
    f.seen_from_above(456, 440, "bot")
    f.seen_from_above(708, 440, "man")
    f.text(432, 538, "AI interviewer, knows the project", "s q")
    f.text(728, 538, "expert", "s r e")
    f.door(744, 310, 52)
    f.way([(224, 366), (410, 366)])
    f.text(244, 356, "asks for an interview", "b o s")
    f.lines(244, 388, 19, ["topic, why, what it", "knows, which expert"], "s oq")
    f.way([(412, 464), (226, 464)])
    f.text(244, 454, "only confirmed cards", "b o s")
    # people
    person(f, 784, 64, 172, 210, 40, "You")
    f.text(800, 126, "result", "b")
    f.text(800, 150, "charter, stop", "b")
    f.text(800, 224, "answer", "b")
    f.text(800, 244, "with one click", "s q")
    f.way([(784, 145), (746, 145)], "lr")
    f.way([(784, 219), (756, 219)], "lr")
    f.way([(916, 274), (916, 308)], "lr")
    f.text(904, 296, "private link", "s r e")
    person(f, 784, 310, 172, 226, 40, "Expert")
    f.text(800, 376, "or you yourself", "b")
    f.lines(800, 398, 20, ["talks in writing,", "can stop and return"], "s q")
    f.text(800, 460, "confirms", "b")
    f.lines(800, 482, 20, ["or changes each card,", "one by one"], "s q")
    f.way([(784, 464), (746, 464)], "lr")
    f.way([(784, 336), (750, 336)], "lr")
    f.text(784, 572, "Outside", "h")
    for y, a, b in [(588, "AI model", ""), (640, "Web", "for some teams")]:
        f.rect(784, y, 172, 40, "wall dash")
        f.text(800, y + 26, a, "b")
        f.text(942, y + 26, b, "s q e")
        f.go([(746, y + 20), (782, y + 20)], both=True)
    # services
    for k, (g, a, b) in enumerate(SERVE):
        x = 256 + k * 97
        f.sign(g, x, 588, "io")
        f.text(x, 634, a, "s b o")
        f.text(x, 653, b, "s b o")


NAMES = {"software": "Software", "discovery": "Discovery", "research": "Research", "experiments": "Experiments", None: "Your own"}


def small_teams(f, y, order):
    for k, t in enumerate(order):
        x = 12 + k * 71.5 + (12.5 if "experiments" in order[:k] else 0)
        w, fill = 80 if t == "experiments" else 67.5, f' fill="{F.TEAM[t]}"' if t else ""
        f.rect(x + w / 2 - 17, y + 48, 34, 19, "ground")
        side = w / 2 - 11
        shape = f"M{x},{y} h{w} v48 h{-side} v14 h-22 v-14 h{-side} Z"
        if t:
            f.add(f'<path{fill} d="{shape}"/>')
        f.add(f'<path class="wall{"" if t else " dash"}" d="{shape}"/>')
        if t:
            f.sign(t, x + w / 2 - 9, y + 6, "iw", .75)
        f.text(x + w / 2, y + (40 if t else 29), NAMES[t], "t m" + (" w" if t else ""))


def services_phone(f, x1, x2, y):
    for k, (g, a) in enumerate([("run", "runs agents"), ("guard", "guards tools and files"), ("check", "runs the checks"), ("ask", "asks people"), ("cost", "counts costs"), ("record", "records all in a ledger")]):
        x, yy = (x1, x2)[k % 2], y + k // 2 * 29
        f.sign(g, x, yy, "ir" if g == "ask" else "io", .75)
        f.text(x + 25, yy + 14, a, "s o")


def outside_phone(f, y):
    f.text(12, y + 22, "Outside", "b")
    f.rect(84, y, 106, 34, "wall dash")
    f.text(96, y + 22, "AI model", "b s")
    f.rect(202, y, 176, 34, "wall dash")
    f.text(214, y + 22, "Web", "b s")
    f.text(366, y + 22, "for some teams", "s q e")
    for x in (137, 260):
        f.go([(x, y - 32), (x, y - 2)], both=True)


def person_phone(f, x, y, w, h, name):
    f.rect(x, y, w, h, "room")
    f.rect(x - 1, y - 1, w + 2, 47, "you")
    f.sign("you", x + w / 2 - 9, y + 6, "iy", .75)
    f.text(x + w / 2, y + 40, name, "s b m y")


def plan_phone(f):
    f.text(12, 32, "Teams", "x")
    f.text(90, 32, "work alone", "q")
    f.rect(12, 104, 366, 660, "core")
    small_teams(f, 48, ["software", "discovery", "research", "experiments", None])
    f.text(72, 146, "Core", "x o")
    f.text(130, 146, "stands between, for every team", "s oq")
    services_phone(f, 72, 214, 162)
    # the people stand in a yard that the core surrounds
    f.rect(284, 262, 96, 503, "ground")
    f.text(72, 265, "asks for a decision", "s b o")
    f.rect(72, 276, 212, 154, "room")
    f.text(86, 304, "Decision", "x")
    f.text(86, 323, "a question with choices", "s")
    f.scale(86, 350)
    f.text(114, 392, "AI", "s m")
    f.text(180, 392, "you", "s m r")
    f.text(86, 418, "AI judges: software team only", "s q")
    f.rect(276, 336, 16, 82, "tab")
    # interview
    f.text(72, 458, "asks for an interview", "s b o")
    f.lines(72, 475, 16, ["topic, why, what it", "knows, which expert"], "s oq")
    f.rect(72, 502, 212, 236, "room")
    f.text(86, 530, "Interview", "x")
    f.text(86, 549, "talk in the browser", "s")
    f.door(284, 516, 34)
    f.seen_from_above(118, 574, "bot", 90)
    f.text(152, 579, "AI interviewer", "s q")
    f.rect(86, 594, 184, 98, "tab")
    f.cards(94, 602, 168, 25, 28.5, CARDS)
    f.seen_from_above(118, 712, "man", 90)
    f.text(160, 722, "expert", "s r")
    f.text(72, 757, "only confirmed cards go back", "s b o")
    for y in (353, 640):
        f.way([(46, 118), (46, y), (70, y)])
        f.add(f'<path class="ao" d="M46,114 l-6,11 h12 Z"/>')
    # people
    person_phone(f, 318, 298, 60, 144, "You")
    f.way([(336, 296), (336, 264)], "lr")
    f.way([(360, 262), (360, 296)], "lr")
    f.lines(348, 361, 15, ["charter,", "stop,", "result"], "s m")
    f.lines(348, 415, 15, ["one", "click"], "s m")
    f.way([(318, 406), (294, 406)], "lr")
    f.way([(348, 442), (348, 498)], "lr")
    f.lines(340, 463, 16, ["private", "link"], "s r e")
    person_phone(f, 318, 500, 60, 124, "Expert")
    f.text(348, 562, "or you", "s b m")
    f.lines(348, 584, 15, ["confirms", "the", "cards"], "s m")
    f.way([(318, 533), (288, 533)], "lr")
    outside_phone(f, 798)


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
    f.text(24, 46, "The team works alone. It needs people for two reasons.", "x")
    # people
    f.text(24, 112, "People", "x")
    f.lines(24, 138, 20, ["you, and the experts", "you invite. You can", "also stop the work."], "q")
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
    f.lines(398, 316, 19, ["topic, why,", "what it knows,", "which expert"], "s o")
    f.lines(614, 316, 19, ["only", "confirmed", "cards"], "s o e")
    f.rect(372, 64, 288, 204, "ask")
    f.rect(372, 64, 288, 34, "you")
    f.text(384, 87, "Knowledge: an interview", "h y")
    f.text(384, 120, "AI interviewer, knows the project", "s q")
    talk(f, 384, 128, 180, ["Which versions of TLS?"], False)
    f.text(648, 178, "you, or an expert by private link", "s q e")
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
    f.text(398, 612, "asks for an interview", "s")
    f.go([(624, 587), (624, 626)])
    f.text(614, 612, "cards", "s e")
    f.go([(776, 626), (776, 587)], both=True)
    f.text(766, 612, "asks for a decision", "s e")
    f.go([(934, 626), (934, 587)])
    f.text(924, 612, "reports the result", "s e")
    f.text(24, 749, "Discovery, Research, Experiments and your own team plug in the same way.", "s q")
    f.text(956, 749, "Outside: the AI model, the web for some teams", "s q e")


def score_phone(f):
    f.lines(12, 34, 24, ["The team works alone.", "It needs people for two reasons."], "h")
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
    f.text(252, 318, "you, or an expert by private link", "s q e")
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
    f.lines(12, 1146, 18, ["One bar is one run, one stroke one entry in the", "ledger. An example, not to scale. Other teams plug in", "the same way. Outside: the AI model, the web for", "some teams."], "s q")


def make(kind, name, title, desc, wide, phone, draw, draw_phone):
    for end, w, h, d in (("", 980, wide, draw), ("-phone", 390, phone, draw_phone)):
        f = MADE[name + end] = kind(name + end, w, h, title, desc, bool(end))
        F.MADE.pop(name + end)
        d(f)


make(Plan, "people", "Teams, core and people", "A plan of a building. On the left are the teams, which work alone. In the middle stands the core as a thick wall. On the right are the people. "
     "The wall has two openings. The first is a counter for a decision: a question with choices, answered with one click. The owner sets a line on the risk from 1 to 4. AI judges may answer up to it, for the software team only. "
     "The second is a room for an interview: an AI interviewer that knows the project talks with an expert, who comes by private link, or with the owner. "
     "Only confirmed cards go back to the team: decisions with reasons, warnings, open points. The work that needs the answer waits, other work goes on.", 704, 844, plan, plan_phone)
make(Score, "interview", "One project with an interview", "A software project from left to right. You give a charter. In design the team lacks knowledge about a crypto module and asks for an interview. A TLS expert talks with an AI interviewer and confirms short cards. "
     "Only these go back. The crypto module waits, other work goes on. In build the team asks for a decision, which you answer with one click. AI judges answer questions up to your line. "
     "Six lines show what the core does all the time: it asks people, runs agents, guards tools and files, runs the checks, records everything and counts costs.", 760, 1216, score_wide, score_phone)

if __name__ == "__main__":
    for name, fig in MADE.items():
        (HERE / f"{name}.svg").write_text(fig.svg())

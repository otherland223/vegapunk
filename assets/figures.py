"""Draws the figures of the documentation: python3 assets/figures.py writes assets/*.svg, each also as NAME-phone.svg.

All colours, type sizes and forms stand here once. A room has an ink edge, a name plate has the colour of its team, a
plug has one step, lines have right angles. The signal colour is only for the human. A dashed edge: planned or outside.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
#          dark       light
COLOUR = {"ground": ("#1d1f21", "#f2f2ef"), "surface": ("#2b2d30", "#ffffff"), "raised": ("#35383c", "#e8e8e4"),
          "line": ("#43464a", "#cfd0cc"), "ink": ("#f4f4f2", "#1d1f21"), "quiet": ("#b4b6b8", "#565a5f"),
          "signal": ("#ff9c80", "#b43c20"), "onsignal": ("#1d1f21", "#ffffff"),
          # on the core, which is made of ink
          "onquiet": ("#565a5f", "#b4b6b8"), "coresignal": ("#b43c20", "#ff9c80")}
TEAM = {"discovery": "#6547b1", "research": "#13706a", "software": "#2457b2", "experiments": "#8d5708"}
RULES = """text{font-family:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;font-size:%dpx;fill:{ink}}
.x{font-size:%dpx}.h{font-size:%dpx}.s{font-size:%dpx}.x,.h,.b{font-weight:650}.m{text-anchor:middle}.e{text-anchor:end}
.mono{font-family:ui-monospace,Menlo,Consolas,"DejaVu Sans Mono",monospace;font-size:13px}
.q{fill:{quiet}}.r{fill:{signal}}.o{fill:{ground}}.oq{fill:{onquiet}}.w{fill:#fff}.y{fill:{onsignal}}
.ground{fill:{ground}}.room{fill:{surface};stroke:{ink};stroke-width:3}.wall{fill:none;stroke:{ink};stroke-width:3}.dash{stroke-dasharray:7 5}
.panel{fill:none;stroke:{quiet};stroke-width:1}.rule{stroke:{line};stroke-width:1}.orule{stroke:{onquiet};stroke-width:1}.core,.a{fill:{ink}}.you,.ar{fill:{signal}}
.l,.lr,.i,.iw,.io,.iy,.ir,.seg{fill:none;stroke:{ink};stroke-width:2}.lr{stroke:{signal}}.seg{stroke:{quiet};stroke-width:1.5}
.i,.iw,.io,.iy,.ir{stroke-linecap:round;stroke-linejoin:round}.iw{stroke:#fff}.io{stroke:{ground}}.iy{stroke:{onsignal}}.ir{stroke:{coresignal}}"""
SIGN = {
    "discovery": '<circle cx="11" cy="11" r="8"/><path d="M21,21 L16.7,16.7"/>',
    "research": '<path d="M10,2 V9 L4,20 A1.5,1.5 0 0 0 5.300,22 H18.700 A1.5,1.5 0 0 0 20,20 L14,9 V2 M8,2 H16 M7,16 H17"/>',
    "software": '<path d="M17,18 L23,12 L17,6 M7,6 L1,12 L7,18 M14,4 L10,20"/>',
    "experiments": '<path d="M2,3 H10 V21 H2 Z M14,3 H22 V21 H14 Z M4,12 L5.500,14 L8,10 M16.300,10.300 L19.700,13.700 M19.700,10.300 L16.300,13.700"/>',
    "run": '<path d="M6,3 L20,12 L6,21 Z"/>', "guard": '<path d="M12,2 L20,5 V12 C20,17 16,20 12,22 C8,20 4,17 4,12 V5 Z"/>',
    "check": '<path d="M3,3 H21 V21 H3 Z M7.500,12 L11,15.500 L17,8.500"/>', "ask": '<path d="M3,3 H21 V17 H9 L4,21.500 V17 H3 Z M8,10 H16"/>',
    "record": '<path d="M4,5 C4,1.500 20,1.500 20,5 C20,8.500 4,8.500 4,5 V19 C4,22.500 20,22.500 20,19 V5 M4,12 C4,15.500 20,15.500 20,12"/>',
    "cost": '<path d="M3,21 V15 M9,21 V7 M15,21 V11 M21,21 V3"/>', "you": '<circle cx="12" cy="7.500" r="4.500"/><path d="M3,22 C3,12.500 21,12.500 21,22"/>',
    "lock": '<path d="M4,11 H20 V22 H4 Z M8,11 V7 C8,1.500 16,1.500 16,7 V11"/>'}
MADE = {}


class Fig:
    def __init__(self, name, w, h, title, desc, phone=False):
        self.name, self.w, self.h, self.title, self.desc, self.out, self.phone = name, w, h, title, desc, [], phone
        self.size = (15, 24, 17, 13) if phone else (16, 28, 18, 15)
        MADE[name] = self

    def add(self, s):
        self.out.append(s)

    def rect(self, x, y, w, h, c):
        self.add(f'<rect class="{c}" x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}"/>')

    def text(self, x, y, s, c=""):
        self.add(f'<text x="{x:g}" y="{y:g}"' + (f' class="{c}"' if c else "") + f'>{s}</text>')

    def lines(self, x, y, step, rows, c=""):
        for k, s in enumerate(rows):
            self.text(x, y + k * step, s, c)

    def sign(self, name, x, y, c="i", k=1.0):
        self.add(f'<g class="{c}" transform="translate({x:g},{y:g})' + (f' scale({k:g})" style="stroke-width:{2 / k:.3g}' if k != 1 else "") + f'">{SIGN[name]}</g>')

    def go(self, points, c="l", both=False, dash=False):
        """A line through the points, with an arrow head at its end."""
        (px, py), (x, y) = points[-2:]
        ends = [(points[-2], points[-1])] + ([(points[1], points[0])] if both else [])
        p = [list(q) for q in points]
        for (ax, ay), (bx, by) in ends:
            dx, dy = (bx > ax) - (bx < ax), (by > ay) - (by < ay)
            p[-1 if (bx, by) == (x, y) else 0] = [bx - 8 * dx, by - 8 * dy]
            wide, back = 6, 11
            self.add(f'<path class="{"ar" if c == "lr" else "a"}" d="M{bx:g},{by:g} L{bx - back * dx - wide * dy:g},{by - back * dy - wide * dx:g} L{bx - back * dx + wide * dy:g},{by - back * dy + wide * dx:g} Z"/>')
        self.add(f'<path class="{c}{" dash" if dash else ""}" d="M' + " L".join(f"{a:g},{b:g}" for a, b in p) + '"/>')

    def plug(self, x, y, side, grow=0):
        """The stepped edge. It starts at x, y in the middle of a side and points down, right or left."""
        g = grow
        pts = [(-32 - g, -2), (-32 - g, 8 + g), (-18 - g, 8 + g), (-18 - g, 20 + g), (18 + g, 20 + g), (18 + g, 8 + g), (32 + g, 8 + g), (32 + g, -2)]
        if side != "down":
            pts = [((a + g * (a < 0) - g * (a > 0)) * .5 - g * (a < 0) + g * (a > 0), b) for a, b in pts]
        turn = {"down": lambda a, b: (x + a, y + b), "right": lambda a, b: (x + b, y - a), "left": lambda a, b: (x - b, y + a)}[side]
        return [turn(a, b) for a, b in pts]

    def poly(self, pts, c="", fill=None, close=True):
        f = f' fill="{fill}"' if fill else ""
        self.add(f'<path{f}' + (f' class="{c}"' if c else "") + ' d="M' + " L".join(f"{a:g},{b:g}" for a, b in pts) + (' Z"/>' if close else '"/>'))

    def socket(self, x, y, side):
        """The free space around a plug that starts at x, y: draw it before the team."""
        self.poly(self.plug(x, y, side, 5), "ground")

    def segments(self, x, y, w, n):
        step = (w + 4) / n
        for k in range(n):
            self.rect(round(x + k * step, 1), y, round(step - 4, 1), 7, "seg")

    def team(self, x, y, w, room, plate, team, name, side="down", dash=False, sign=True, pad=14):
        """A room above its name plate, with the plug at the plate (down) or in the middle of a side."""
        bottom = y + room + plate
        at = (x + w / 2, bottom) if side == "down" else (x + w, y + room + plate / 2) if side == "right" else (x, y + room + plate / 2)
        p, colour = self.plug(*at, side), TEAM.get(team)
        d = " dash" if dash else ""
        if room and not dash:
            self.rect(x, y, w, room, "room")
        if colour:
            self.add(f'<rect x="{x:g}" y="{y + room:g}" width="{w:g}" height="{plate:g}" fill="{colour}"/>')
            self.poly(p, fill=colour)
        p[0], p[-1] = ((p[0][0], at[1]), (p[-1][0], at[1])) if side == "down" else ((at[0], p[0][1]), (at[0], p[-1][1]))
        a, b, c, e = (x, y), (x + w, y), (x + w, bottom), (x, bottom)
        edge = {"down": [a, b, c] + p[::-1] + [e], "right": [a, b] + p[::-1] + [c, e], "left": [a, b, c, e] + p[::-1]}[side]
        self.poly(edge, "wall" + d)
        if room:
            self.add(f'<path class="wall{d}" d="M{x:g},{y + room:g} H{x + w:g}"/>')
        ty, c = y + room + plate / 2 + 6, " w" if colour else ""
        if sign and colour:
            self.sign(team, x + 11, y + room + plate / 2 - 9, "iw", .75)
        self.text(x + (38 if sign and colour else pad), ty, name, ("b" if not self.phone and w < 160 else "h" if w > 130 else "b") + c)

    def svg(self):
        def css(mode, rules):
            for k, v in COLOUR.items():
                rules = rules.replace("{" + k + "}", v[mode])
            return rules
        rules = RULES % self.size
        dark = []      # only what differs from light
        for a, b in zip(css(1, rules).replace("}", "}\n").splitlines(), css(0, rules).replace("}", "}\n").splitlines()):
            if a.strip() and a != b:
                pick, body = b[:-1].split("{")
                old = a[:-1].split("{")[1].split(";")
                dark.append(pick + "{" + ";".join(d for d in body.split(";") if d not in old) + "}")
        return "\n".join([f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img" aria-labelledby="title desc">',
                          "<!-- made by assets/figures.py -->", f'<title id="title">{self.title}</title>', f'<desc id="desc">{self.desc}</desc>', "<style>", css(1, rules),
                          "@media (prefers-color-scheme:dark){" + "".join(dark) + "}", "</style>",
                          f'<rect class="ground" width="{self.w}" height="{self.h}"/>', *self.out, "</svg>", ""])


def human(f, x, y, w, h, title, rows=(), big=False):
    f.rect(x, y, w, h, "you")
    f.sign("you", x + 16, y + 16, "iy")
    f.text(x + 50, y + 35, title, "x y" if big else "h y")
    f.lines(x + 16, y + (70 if big else 64), 21, rows, "y")


def both(name, title, desc, wide, phone, draw, draw_phone):
    f = Fig(name, 900, wide, title, desc)
    draw(f)
    f = Fig(name + "-phone", 360, phone, title, desc, True)
    draw_phone(f)


# ---------------------------------------------------------------- one core, many teams
TEAMS = [("discovery", "Discovery", "idea", "brief", 4), ("research", "Research", "question", "report", 12),
         ("software", "Software", "brief", "release", 6), ("experiments", "Experiments", "design", "data set", 3)]
YOURS = ["stages", "roles", "prompts", "checks", "limits"]
CORE = [("run", "runs agents", "one run per task"), ("guard", "guards them", "tools and files"), ("check", "requires checks", "made by programs"),
        ("ask", "asks you", "when you decide"), ("record", "records it all", "in one ledger"), ("cost", "counts costs", "of every run")]


def core_wide(f):
    f.text(24, 38, "Included today", "h")
    f.segments(532, 28, 26, 1)
    f.text(704, 38, "one box, one stage", "s q e")
    f.text(728, 38, "Yours", "h")
    f.rect(24, 216, 852, 200, "core")
    for k, (t, name, a, b, n) in enumerate(TEAMS):
        x = 24 + k * 176
        f.socket(x + 76, 208, "down")
        f.team(x, 56, 152, 112, 40, t, name)
        f.text(x + 14, 84, f"from {a}", "q")
        f.text(x + 14, 108, f"to {b}", "h")
        f.text(x + 14, 136, f"{n} stages", "s q")
        f.segments(x + 14, 146, 124, n)
    f.socket(802, 208, "down")
    f.team(728, 56, 148, 92, 36, None, "Your team", dash=True)
    f.lines(742, 80, 25, ["stages, roles,", "prompts, checks,", "limits"], "s")
    f.text(48, 292, "One core", "x o")
    f.text(196, 292, "the same for every team", "oq")
    for (s, a, b), x in zip(CORE, (48, 180, 308, 456, 592, 728)):
        f.sign(s, x, 318, "ir" if s == "ask" else "io")
        f.text(x, 370, a, "b o")
        f.text(x, 392, b, "s oq")


def core_phone(f):
    f.rect(12, 12, 150, 688, "core")
    f.lines(26, 46, 27, ["One", "core"], "x o")
    f.lines(26, 96, 18, ["the same for", "every team"], "s oq")
    for k, (s, a, b) in enumerate(CORE):
        y = 146 + k * 90
        f.sign(s, 26, y, "ir" if s == "ask" else "io")
        f.text(26, y + 46, a, "s b o")
        f.text(26, y + 63, b, "s oq")
    f.text(178, 30, "Included today", "b")
    for k, (t, name, a, b, n) in enumerate(TEAMS):
        y = 42 + k * 116
        f.socket(170, y + 82, "left")
        f.team(170, y, 178, 64, 36, t, name, "left")
        f.text(184, y + 27, f"{a} to {b}", "s")
        f.segments(184, y + 43, 86, n)
        f.text(336, y + 51, f"{n} stages", "s q e")
    f.text(178, 524, "Yours", "b")
    f.socket(170, 666, "left")
    f.team(184, 536, 164, 112, 36, None, "Your team", "left", dash=True)
    f.lines(200, 558, 20, YOURS, "s")


both("core-and-teams", "One core, many teams",
     "One solid core has five sockets. Four teams of the same shape are plugged in and included today: Discovery, from idea to brief in 4 stages. Research, from question to report in 12 stages. "
     "Software, from brief to release in 6 stages. Experiments, from design to data set in 3 stages. A fifth team, yours, stands before the open socket. It lists what you define: stages, roles, prompts, checks and limits. "
     "The core runs agents, guards them, requires checks, asks you, records everything and counts costs, the same for every team.", 440, 712, core_wide, core_phone)


# ---------------------------------------------------------------- the whole system
def arch_wide(f):
    f.rect(24, 112, 672, 520, "panel")
    f.text(40, 138, "Your machine", "s q")
    human(f, 256, 24, 208, 56, "You")
    f.go([(320, 80), (320, 136)], "lr")
    f.go([(408, 136), (408, 80)], "lr")
    f.text(308, 102, "charter, answers", "s r e")
    f.text(420, 102, "questions", "s r")
    f.rect(256, 136, 208, 60, "room")
    f.text(360, 161, "Web page or terminal", "b m")
    f.text(360, 182, "charter: terminal only", "s q m")
    f.go([(360, 198), (360, 224)], both=True)
    f.rect(256, 224, 208, 392, "core")
    f.text(304, 260, "Core", "x o")
    for k, (s, n) in enumerate([("ask", "Questions"), ("run", "Runner"), ("guard", "Guard"), ("check", "Checks"), ("merge", "Merge"), ("record", "Ledger")]):
        y = 276 + k * 52
        f.add(f'<path class="orule" d="M304,{y} H464"/>')
        f.sign(s, 304, y + 15, "ir" if s == "ask" else "io", .92)
        f.text(340, y + 32, n, "h o")
    f.text(340, 606, "the one record", "s oq")
    f.text(40, 264, "Teams plug in", "h")
    for k, (t, n, *_) in enumerate(TEAMS):
        y = 280 + k * 64
        f.socket(248, y + 22, "right")
        f.team(40, y, 208, 0, 44, t, n, "right")
    f.socket(248, 558, "right")
    f.team(40, 536, 208, 0, 44, None, "Your own", "right", dash=True)
    f.text(544, 312, "The work", "h")
    f.rect(544, 328, 136, 104, "room")
    f.text(560, 360, "Agents", "h")
    f.lines(560, 384, 20, ["short runs,", "own worktrees"], "s q")
    f.go([(466, 354), (542, 354)], both=True)
    f.text(504, 344, "tasks", "s m")
    f.go([(466, 406), (542, 406)], both=True)
    f.text(504, 396, "tool calls", "s m")
    f.rect(544, 440, 136, 36, "room")
    f.text(560, 464, "Sandbox", "b")
    f.go([(466, 458), (542, 458)], both=True)
    f.rect(544, 492, 136, 36, "room")
    f.text(560, 516, "Project repos", "b")
    f.go([(466, 510), (542, 510)])
    f.text(736, 312, "Outside", "h")
    for y, h, a, b in [(328, 52, "Claude model", None), (388, 64, "Web", "for two teams"), (536, 64, "Trace export", "optional")]:
        f.rect(736, y, 140, h, "wall dash")
        f.text(752, y + (32 if not b else 28), a, "b")
        if b:
            f.text(752, y + 48, b, "s q")
    f.go([(682, 354), (734, 354)], both=True)
    f.go([(682, 412), (734, 412)], both=True)
    f.go([(464, 568), (734, 568)])


def arch_phone(f):
    human(f, 136, 12, 192, 54, "You")
    f.rect(12, 104, 338, 610, "panel")
    f.lines(22, 126, 17, ["Your", "machine"], "s q")
    f.go([(188, 66), (188, 120)], "lr")
    f.go([(280, 120), (280, 66)], "lr")
    f.text(178, 90, "charter, answers", "s r e")
    f.text(270, 90, "questions", "s r e")
    f.rect(136, 120, 192, 54, "room")
    f.text(232, 143, "Web page or terminal", "b m")
    f.text(232, 162, "charter: terminal only", "s q m")
    f.go([(232, 176), (232, 208)], both=True)
    f.rect(136, 208, 192, 350, "core")
    f.text(172, 239, "Core", "x o")
    for k, (s, n) in enumerate([("ask", "Questions"), ("run", "Runner"), ("guard", "Guard"), ("check", "Checks"), ("merge", "Merge"), ("record", "Ledger")]):
        y = 252 + k * 48
        f.add(f'<path class="orule" d="M172,{y} H328"/>')
        f.sign(s, 172, y + 13, "ir" if s == "ask" else "io", .92)
        f.text(206, y + 30, n, "h o")
    f.text(206, 542, "the one record", "s oq")
    f.text(20, 240, "Teams", "h")
    for k, (t, n, *_) in enumerate(TEAMS):
        y = 256 + k * 58
        f.socket(130, y + 20, "right")
        f.team(20, y, 110, 0, 40, t, n, "right", sign=False, pad=8)
    f.socket(130, 508, "right")
    f.team(20, 488, 110, 0, 40, None, "Your own", "right", dash=True, pad=8)
    f.text(20, 602, "The work", "h")
    f.go([(232, 614), (232, 560)])
    f.text(222, 586, "tasks, results", "s q e")
    f.add('<path class="l" d="M74,624 V614 H278 V624 M180,614 V624"/>')
    for x, w, a in [(20, 104, ["Agents", "short runs"]), (132, 92, ["Sandbox", "runs code"]), (232, 96, ["Projects", "repositories"])]:
        f.rect(x, 626, w, 64, "room")
        f.text(x + 8, 653, a[0], "b")
        f.text(x + 8, 674, a[1], "s q")
    f.go([(74, 692), (74, 752)], both=True)
    f.text(88, 740, "Outside", "h")
    f.rect(20, 754, 186, 56, "wall dash")
    f.text(34, 777, "Claude model", "b")
    f.text(34, 797, "web for two teams", "s q")
    f.rect(222, 754, 126, 56, "wall dash")
    f.text(236, 777, "Trace export", "b")
    f.text(236, 797, "optional", "s q")
    f.go([(328, 516), (339, 516), (339, 752)])


SIGN["merge"] = '<circle cx="6" cy="5" r="3"/><circle cx="6" cy="19" r="3"/><circle cx="19" cy="14" r="3"/><path d="M6,8 V16 M6,8 C6,12 10,14 16,14"/>'
both("architecture", "The whole system",
     "You are at the top. You give a charter in the terminal. Questions come to the web page and the terminal, and you can answer in both. In the middle is one core with questions, runner, guard, checks, merge and, below them all, the ledger, the one record. "
     "The discovery, research, software and experiment teams plug into the core from the left with the same plug, and a fifth socket is free for your own team. On the right the core gives tasks to agents, runs code in a sandbox and merges into the project repositories. "
     "Outside your machine are the Claude model, the web for the discovery and research teams and an optional trace export.", 656, 822, arch_wide, arch_phone)


# ---------------------------------------------------------------- one project, two teams
def path_wide(f):
    f.rect(24, 24, 852, 288, "panel")
    f.text(44, 66, "One project", "x")
    for x, a in [(276, "one goal"), (404, "one spending limit"), (620, "one plan")]:
        f.text(x, 64, a, "h")
    for x, w, t, n, rows in [(44, 216, "discovery", "Discovery", ["Does it exist already?", "What is the smallest", "useful version?"]), (548, 152, "software", "Software", ["builds it", "and releases it"])]:
        plate(f, x, 96, w, 120, 40, t, n)
        f.lines(x + 16, 128, 24, rows)
    f.go([(262, 176), (290, 176)])
    f.rect(292, 120, 88, 112, "room")
    f.sign("lock", 322, 138, "i", 1.2)
    f.lines(336, 196, 20, ["locked", "result"], "m")
    f.go([(382, 176), (406, 176)])
    human(f, 408, 120, 104, 112, "You", ["decide:", "go or stop"])
    f.go([(512, 176), (546, 176)], "lr")
    f.go([(460, 232), (460, 276)], "lr")
    f.text(474, 276, "stop", "b r")
    f.rect(740, 96, 116, 160, "wall dash")
    f.text(756, 128, "Later", "h")
    f.text(756, 154, "measure it", "q")
    f.go([(702, 176), (738, 176)], dash=True)
    f.text(24, 344, "The plain case is one project with one team. A dashed edge means planned.", "q")


def plate(f, x, y, w, room, high, team, name):
    f.rect(x, y, w, room, "room")
    f.add(f'<rect x="{x}" y="{y + room}" width="{w}" height="{high}" fill="{TEAM[team]}"/>')
    f.rect(x, y + room, w, high, "wall")
    f.sign(team, x + 12, y + room + high / 2 - 9, "iw", .75)
    f.text(x + 40, y + room + high / 2 + 6, name, "h w")


def path_phone(f):
    f.text(12, 40, "One project", "x")
    f.text(12, 68, "one goal, one spending limit, one plan", "s b")
    f.add('<path class="panel" d="M12,88 H348"/>')
    plate(f, 12, 120, 336, 68, 38, "discovery", "Discovery")
    f.lines(26, 147, 23, ["Does it exist already?", "What is the smallest useful version?"])
    f.go([(92, 228), (92, 254)])
    f.rect(12, 256, 160, 84, "room")
    f.sign("lock", 28, 270)
    f.text(64, 290, "locked", "b")
    f.text(28, 322, "the result")
    f.go([(174, 298), (200, 298)])
    human(f, 202, 256, 146, 84, "You", ["decide"])
    f.go([(320, 340), (320, 372)], "lr")
    f.text(310, 366, "stop", "b r e")
    f.go([(234, 340), (234, 396)], "lr")
    plate(f, 12, 398, 336, 44, 38, "software", "Software")
    f.text(26, 426, "builds it and releases it")
    f.go([(92, 482), (92, 506)], dash=True)
    f.rect(12, 508, 336, 48, "wall dash")
    f.text(26, 538, "Later: measure it")
    f.lines(12, 584, 19, ["The plain case: one project, one team.", "A dashed edge means planned."], "s q")


both("project-path", "One project, one or more teams",
     "One project has one goal, one spending limit and one plan. The Discovery team works first: does it exist already, and what is the smallest useful version? Its result is locked. Then you decide: go on, or stop. "
     "If you go on, the Software team builds and releases it. A dashed room says: later, measure it. The plain case is one project with one team.", 364, 616, path_wide, path_phone)


# ---------------------------------------------------------------- risk levels
LEVELS = [(4, "cannot be undone", "delete data, spend money"), (3, "costly to undo", "who may read private data"),
          (2, "can be undone", "choose a default port"), (1, "small, cheap to undo", "how to read one sentence")]


def risk_wide(f):
    f.text(24, 40, "How hard is it to undo?", "h")
    f.text(640, 40, "Who answers?", "h")
    for k, (n, a, b) in enumerate(LEVELS):
        y = 56 + k * 80 + (56 if n < 3 else 0)
        f.rect(24, y, 560, 80, "room")
        f.add(f'<path class="rule" d="M88,{y + 2} V{y + 78}"/>')
        f.text(56, y + 50, str(n), "x m")
        f.text(108, y + 35, a, "h")
        f.text(108, y + 60, b, "q")
    human(f, 640, 56, 236, 160, "You", ["decide above the line,", "and you can overrule", "the judges below it"], True)
    f.rect(640, 272, 236, 160, "room")
    f.text(656, 307, "AI judges", "h")
    f.lines(656, 336, 21, ["answer at and below", "the line: two advise,", "a third decides"])
    f.text(656, 414, "software team only", "b")
    f.add('<path class="lr" style="stroke-width:3" d="M24,244 H40 M344,244 H876"/>')
    f.text(52, 250, "the line that you set, here at 2", "h r")
    f.go([(586, 392), (612, 392), (612, 176), (586, 176)])
    f.lines(568, 171, 21, ["the program", "raises it to 3"], "e")
    f.lines(568, 387, 21, ["a security question,", "rated 1 by its agent"], "e")
    for y, a, b in [(464, "No line set", "You answer everything. This is the start setting."), (490, "Line at 4", "Judges also answer level 4, except questions that are always yours."),
                    (516, "Other teams", "No judges. You answer everything.")]:
        f.text(24, y, a, "b")
        f.text(140, y, b, "q")


def risk_phone(f):
    human(f, 12, 12, 336, 96, "You", ["decide above the line, and you can", "overrule the judges"])
    for k, (n, a, b) in enumerate(LEVELS):
        y = 120 + k * 66 + (48 if n < 3 else 0)
        f.rect(12, y, 336, 66, "room")
        f.add(f'<path class="rule" d="M60,{y + 2} V{y + 64}"/>')
        f.text(36, y + 42, str(n), "x m")
        f.text(74, y + 28, a, "h")
        f.text(74, y + 50, b, "q")
    f.add('<path class="lr" style="stroke-width:3" d="M12,276 H26 M296,276 H348"/>')
    f.text(36, 282, "the line that you set, here at 2", "b r")
    f.rect(12, 444, 336, 92, "room")
    f.text(28, 472, "AI judges", "h")
    f.text(334, 472, "software team only", "s b e")
    f.lines(28, 496, 21, ["answer at and below the line:", "two advise, a third decides"])
    y = 566
    for a, rows in [("Raised by the program", ["A security question, rated 1 by its agent,", "becomes 3."]), ("No line set", ["You answer everything. This is the start", "setting."]),
                    ("Line at 4", ["Judges also answer level 4, except", "questions that are always yours."]), ("Other teams", ["No judges. You answer everything."])]:
        f.text(12, y, a, "b")
        f.lines(12, y + 20, 19, rows, "q")
        y += 34 + 19 * len(rows)


both("risk-levels", "Risk levels: who may answer a question",
     "Every question of an agent has a risk level from 1 to 4. Level 4 cannot be undone, for example to delete data or spend money. Level 3 is costly to undo, for example who may read private data. Level 2 can be undone, for example a default port. Level 1 is small. "
     "The owner sets a line, here at level 2. The owner decides above the line. AI judges answer at and below it, in the software team only: two advise, a third decides. The program raises a level that is too low for its kind of question: a security question that an agent rated 1 becomes 3. "
     "The owner can overrule the judges. Without a line the owner answers everything, and this is the start setting. With the line at 4 the judges also answer level 4, except questions that are always the owner's.", 540, 828, risk_wide, risk_phone)


# ---------------------------------------------------------------- one stage
def rings(f, x, y, n):
    for k in range(n):
        s = 12 + k * 14
        f.add(f'<rect class="l" style="stroke-width:1.500" x="{x - s / 2:g}" y="{y - s / 2:g}" width="{s}" height="{s}" rx="{s * .4:g}"/>')


def loop_wide(f):
    for x, w, a, b in [(24, 176, "An agent works", "one task, one role"), (228, 192, "A program checks", "tests and rules"), (480, 168, "Agents review", "never the author"), (728, 148, "Next stage", "the gate opens")]:
        f.rect(x, 24, w, 80, "room")
        f.text(x + 16, 57, a, "h")
        f.text(x + 16, 82, b, "s q")
    f.go([(202, 64), (226, 64)])
    f.go([(422, 64), (478, 64)])
    f.text(449, 54, "passed", "s m")
    f.go([(650, 64), (726, 64)])
    f.text(687, 54, "accepted", "s m")
    f.go([(324, 106), (324, 166)])
    f.text(336, 142, "failed", "s")
    f.go([(564, 106), (564, 166)])
    f.text(576, 142, "revise", "s")
    f.rect(228, 168, 420, 112, "room")
    rings(f, 284, 224, 6)
    f.text(344, 210, "Is a round left?", "h")
    f.text(344, 236, "The program counts. Each ring", "s q")
    f.text(344, 256, "is one round of work sent back.", "s q")
    f.go([(226, 224), (112, 224), (112, 106)])
    f.text(124, 214, "yes: again", "s")
    f.go([(650, 224), (726, 224)], "lr")
    f.text(687, 214, "no", "s r m")
    human(f, 728, 168, 148, 112, "You", ["get a question"])


def loop_phone(f):
    for y, a, b in [(12, "An agent works", "one task, one role"), (116, "A program checks", "tests and rules"), (220, "Agents review", "never the author")]:
        f.rect(12, y, 188, 68, "room")
        f.text(26, y + 29, a, "h")
        f.text(26, y + 51, b, "s q")
    f.go([(60, 82), (60, 114)])
    f.go([(60, 186), (60, 218)])
    f.text(72, 206, "passed", "s")
    f.go([(60, 290), (60, 346)])
    f.text(72, 322, "accepted", "s")
    f.rect(12, 348, 156, 84, "room")
    f.text(26, 382, "Next stage", "h")
    f.text(26, 406, "the gate opens", "s q")
    f.rect(254, 116, 94, 176, "room")
    rings(f, 301, 162, 5)
    f.lines(264, 218, 19, ["Is a", "round left?"], "s b")
    f.text(264, 262, "one ring:", "s q")
    f.text(264, 279, "one round", "s q")
    f.go([(202, 150), (252, 150)])
    f.text(228, 141, "failed", "s m")
    f.go([(202, 254), (252, 254)])
    f.text(228, 245, "revise", "s m")
    f.go([(303, 114), (303, 46), (202, 46)])
    f.text(293, 68, "yes, again", "s e")
    f.go([(303, 294), (303, 346)], "lr")
    f.text(293, 322, "no", "s r e")
    human(f, 192, 348, 156, 84, "You", ["get a question"])


both("stage-loop", "One stage",
     "An agent works. The program runs the checks. Other agents review the work. Work that is accepted goes to the next stage. Failed or revised work starts a new round while rounds are left. When none is left, the owner gets a question. Each ring stands for one round of work that was sent back.",
     304, 444, loop_wide, loop_phone)


# ---------------------------------------------------------------- the life of a task
def task_wide(f):
    for x, w, a, b in [(24, 156, "Queue", "oldest task first"), (228, 176, "An agent works", "in its own copy"), (452, 192, "A program checks", "not the agent"), (692, 184, "Accepted", "the change goes in")]:
        f.rect(x, 64, w, 80, "room")
        f.text(x + 16, 97, a, "h")
        f.text(x + 16, 122, b, "s q")
    f.go([(182, 104), (226, 104)])
    f.go([(406, 104), (450, 104)])
    f.go([(646, 104), (690, 104)])
    f.go([(548, 62), (548, 32), (102, 32), (102, 62)])
    f.rect(186, 20, 262, 24, "ground")
    f.text(317, 37, "failed: try again, tries are counted", "s m")
    f.go([(548, 146), (548, 226), (690, 226)], "lr")
    f.lines(560, 184, 20, ["no try left, or", "a rule broken"], "s r")
    human(f, 692, 176, 184, 88, "You", ["get a question"])
    f.rect(24, 176, 480, 88, "core")
    f.sign("record", 44, 208, "io")
    f.text(82, 230, "Ledger", "x o")
    f.lines(210, 214, 22, ["keeps every try, passed or failed,", "with its time and cost"], "o")


def task_phone(f):
    for y, a, b in [(12, "Queue", "oldest task first"), (116, "An agent works", "in its own copy"), (220, "A program checks", "not the agent"), (324, "Accepted", "the change goes in")]:
        f.rect(12, y, 188, 68, "room")
        f.text(26, y + 29, a, "h")
        f.text(26, y + 51, b, "s q")
        if y < 300:
            f.go([(60, y + 70), (60, y + 102)])
    f.go([(202, 240), (244, 240), (244, 46), (202, 46)])
    f.lines(256, 128, 19, ["failed:", "try again,", "tries are", "counted"], "s")
    f.go([(202, 272), (280, 272), (280, 322)], "lr")
    f.lines(256, 230, 17, ["no try left, or", "a rule broken"], "s r")
    human(f, 216, 324, 132, 84, "You", ["get a question"])
    f.rect(12, 432, 336, 78, "core")
    f.sign("record", 26, 444, "io")
    f.text(62, 465, "Ledger", "x o")
    f.text(26, 494, "every try, with its time and cost", "o")


both("task-life", "The life of a task",
     "A task waits in a queue. An agent works on it in its own copy. The program checks the result. An accepted change goes into the project. A failed task is tried again, and when no try is left, or a rule was broken, the owner gets a question. The ledger keeps every try, passed or failed, with its time and cost.",
     288, 522, task_wide, task_phone)


# ---------------------------------------------------------------- the life of a question
def question_wide(f):
    f.text(24, 40, "The project that asks", "h")
    f.rect(24, 56, 268, 80, "room")
    f.text(40, 90, "works", "h")
    f.text(40, 115, "until a decision is yours", "s q")
    human(f, 292, 56, 296, 80, "waits for you", ["The work that it holds stands still"])
    f.rect(588, 56, 288, 80, "room")
    f.text(604, 90, "goes on", "h")
    f.text(604, 115, "your choice became new tasks", "s q")
    for x, a in [(292, "asked"), (588, "answered")]:
        f.go([(x, 164), (x, 138)], "lr")
        f.text(x + 12, 164, a, "s r")
    f.text(24, 200, "All other projects", "h")
    f.rect(24, 216, 852, 56, "room")
    f.text(40, 250, "go on all the time", "h")


def question_phone(f):
    f.lines(12, 32, 20, ["The project", "that asks"], "b")
    f.lines(236, 32, 20, ["All other", "projects"], "b")
    f.rect(12, 64, 208, 76, "room")
    f.text(26, 94, "works", "h")
    f.text(26, 118, "until a decision is yours", "s q")
    human(f, 12, 140, 208, 108, "waits for you", ["The work that it", "holds stands still"])
    f.rect(12, 248, 208, 76, "room")
    f.text(26, 278, "goes on", "h")
    f.text(26, 302, "your choice became tasks", "s q")
    f.rect(236, 64, 112, 260, "room")
    f.lines(250, 180, 22, ["go on all", "the time"], "h")


both("question-life", "The life of a question",
     "A project works until it has a question for the owner. The work that the question holds stands still, and goes on when the answer becomes new tasks. All other projects go on all the time.", 296, 336, question_wide, question_phone)


# ---------------------------------------------------------------- the inside of a team
PARTS = [("Stages", "requirements to release", "pack.py: STAGES", ["Opens the next stage only when", "the results its gate needs are recorded"], ["Opens the next stage", "only when the results", "its gate needs exist"]),
         ("Roles", "authors and reviewers", "pack.py: TASK_TYPES", ["Starts one short run for each task,", "limited to the tools and files it is given"], ["Starts one short run", "for each task, with", "limited tools and files"]),
         ("Prompts", "instructions for each role", "prompts/*.md", ["Gives the agent its instructions", "at the start of the run"], ["Gives them to the agent", "at the start of the run"]),
         ("Checks", "tests, build, start", "pack.py: RUNNER_TASKS", ["Runs them as programs, not agents,", "and records the result"], ["Runs them as programs,", "not agents, and records", "the result"]),
         ("Limits", "rounds and time", "REVIEW_ROUNDS, timeout_s", ["Stops a run that takes too long. The", "code of the team counts the rounds"], ["Stops a run that takes", "too long. The team", "counts the rounds"])]


def inside_wide(f):
    f.add(f'<rect x="24" y="24" width="428" height="56" fill="{TEAM["software"]}"/>')
    f.rect(24, 24, 428, 56, "wall")
    f.sign("software", 40, 40, "iw")
    f.text(80, 59, "Software team", "h w")
    f.text(436, 58, "factory/packs/software/", "mono w e")
    f.rect(462, 24, 414, 460, "core")
    f.text(508, 60, "The core", "x o")
    f.text(644, 60, "what it does with each", "oq")
    for k, (a, b, m, rows, _) in enumerate(PARTS):
        y = 80 + k * 72
        f.socket(452, y + 36, "right")
        f.rect(24, y, 428, 72, "room")
        p = f.plug(452, y + 36, "right")
        f.poly(p, fill=TEAM["software"])
        f.poly(p, "wall", close=False)
        f.text(40, y + 32, a, "h")
        f.text(40, y + 55, b, "q")
        f.text(436, y + 31, m, "mono q e")
        f.lines(508, y + 32, 22, rows, "o")
        f.add(f'<path class="orule" d="M508,{y} H860"/>')
    f.text(24, 470, "It also has its own tools, such as the build.", "s q")
    f.add('<path class="orule" d="M508,440 H860"/>')
    f.text(508, 468, "The same code for every team.", "b o")


def inside_phone(f):
    f.add(f'<rect x="12" y="12" width="138" height="60" fill="{TEAM["software"]}"/>')
    f.rect(12, 12, 138, 60, "wall")
    f.sign("software", 22, 30, "iw")
    f.lines(56, 38, 20, ["Software", "team"], "b w")
    f.rect(158, 12, 190, 520, "core")
    f.text(188, 40, "The core", "h o")
    f.text(188, 60, "the same for all", "s oq")
    for k, (a, b, m, _, rows) in enumerate(PARTS):
        y = 72 + k * 88
        f.socket(150, y + 44, "right")
        f.rect(12, y, 138, 88, "room")
        p = f.plug(150, y + 44, "right")
        f.poly(p, fill=TEAM["software"])
        f.poly(p, "wall", close=False)
        f.text(24, y + 34, a, "h")
        f.lines(24, y + 55, 17, {"requirements to release": ["requirements", "to release"], "authors and reviewers": ["authors", "and reviewers"], "instructions for each role": ["instructions", "for each role"],
                                 "tests, build, start": ["tests, build,", "start"], "rounds and time": ["rounds", "and time"]}[b], "s q")
        f.lines(188, y + 30, 18, rows, "s o")
        f.add(f'<path class="orule" d="M188,{y} H336"/>')


both("team-inside", "What is inside a team folder",
     "The software team is one folder with five parts, and the core uses each part. Stages: the core opens the next one only when the results its gate needs are recorded. Roles: it starts one short run for each task, limited to the tools and files it is given. Prompts: it gives them to the agent. "
     "Checks: it runs them as programs and records the result. Limits: it stops a run that takes too long. The code of the team counts the rounds. The team also has its own tools.", 508, 544, inside_wide, inside_phone)


# ---------------------------------------------------------------- the stages of the software team
STAGES = [("Requirements", ["what must", "be true"]), ("Design", ["how it", "is built"]), ("Tests", ["written before", "the code"]), ("Build", ["the code"]), ("Verify", ["proof for each", "requirement"]), ("Release", ["documents", "for the user"])]


def stages_wide(f):
    f.text(24, 36, "A fault goes back to the stage where it began", "b")
    f.add('<path class="l" d="M669,102 V60 M807,102 V60 H105"/>')
    for k in range(4):
        x = 255 + 138 * (k - 1) if k else 105
        f.go([(x, 60), (x, 102)])
    for k, (a, rows) in enumerate(STAGES):
        x = 48 + 138 * k if k else 24
        f.rect(x, 104, 138 if k else 162, 136, "room")
        f.text(x + 14, 142, str(k + 1), "x")
        f.text(x + 14, 174, a, "h")
        f.lines(x + 14, 198, 20, rows, "q")
    f.add(f'<rect x="24" y="240" width="852" height="48" fill="{TEAM["software"]}"/>')
    f.rect(24, 240, 852, 48, "wall")
    f.sign("software", 38, 252, "iw")
    f.text(76, 270, "Software team", "h w")
    f.text(860, 270, "In every stage an agent works, a program checks, other agents review", "w e")
    f.go([(40, 326), (40, 292)])
    f.text(54, 322, "starts with a product card")
    f.go([(860, 292), (860, 326)])
    f.text(846, 322, "ends with a released product", "e")


def stages_phone(f):
    f.text(12, 30, "starts with a product card", "s q")
    f.add(f'<rect x="12" y="44" width="268" height="44" fill="{TEAM["software"]}"/>')
    f.rect(12, 44, 268, 44, "wall")
    f.sign("software", 26, 54, "iw")
    f.text(62, 72, "Software team", "h w")
    for k, (a, rows) in enumerate(STAGES):
        y = 88 + 64 * k
        f.rect(12, y, 268, 64, "room")
        f.text(36, y + 41, str(k + 1), "x m")
        f.text(62, y + 28, a, "h")
        f.text(62, y + 49, " ".join(rows), "s q")
        if k < 4:
            f.go([(320, y + 32), (282, y + 32)])
    f.add('<path class="l" d="M282,376 H320 M282,440 H320 V120"/>')
    f.lines(12, 500, 20, ["A fault goes back to the stage", "where it began."], "b")
    f.lines(12, 550, 20, ["In every stage an agent works, a program", "checks and other agents review."], "q")
    f.text(12, 598, "ends with a released product", "s q")


both("software-stages", "The six stages of the software team",
     "A product card goes through six stages: 1 requirements, what must be true. 2 design, how it is built. 3 tests, written before the code. 4 build, the code. 5 verify, proof for each requirement. 6 release, documents for the user. "
     "A fault goes back to the stage where it began: requirements, design, tests or build. In every stage an agent works, a program checks and other agents review.", 344, 612, stages_wide, stages_phone)


# ---------------------------------------------------------------- one requirement
def trace_wide(f):
    f.add(f'<rect x="24" y="24" width="852" height="64" fill="{TEAM["software"]}"/>')
    f.rect(24, 24, 852, 64, "wall")
    f.sign("software", 44, 44, "iw")
    f.text(84, 66, "REQ-002", "x w")
    f.text(232, 63, "a tool that is already lent is refused", "h w")
    f.text(856, 62, "requirement", "s w e")
    for x, w, a, b, rows in [(24, 264, "Design", "2 components, 2 work packages", [("HTTP server", ""), ("Shelf", "")]),
                             (356, 240, "Tests", "one for each criterion", [("TC-0002", "passed"), ("TC-0005", "passed")]), (664, 212, "Verdict", "one for the requirement", [("VR-REQ-002", "verified")])]:
        f.rect(x, 144, w, 144, "room")
        f.text(x + 16, 174, a, "h")
        f.text(x + 16, 198, b, "s q")
        f.go([(x + w / 2, 142), (x + w / 2, 91)])
        for k, (c, d) in enumerate(rows):
            f.add(f'<path class="rule" d="M{x + 2},{212 + 38 * k} H{x + w - 2}"/>')
            f.text(x + 16, 237 + 38 * k, c, "b")
            if d:
                f.text(x + w - 16, 237 + 38 * k, d, "s q e")
    f.text(168, 122, "belongs to", "s q")
    f.go([(354, 269), (291, 269)])


def trace_phone(f):
    f.add(f'<rect x="12" y="12" width="312" height="76" fill="{TEAM["software"]}"/>')
    f.rect(12, 12, 312, 76, "wall")
    f.text(28, 45, "REQ-002", "x w")
    f.text(308, 42, "requirement", "s w e")
    f.text(28, 72, "a tool that is already lent is refused", "s w")
    f.add('<path class="l" d="M28,98 V478 M28,190 H50 M28,350 H50 M28,478 H50"/>')
    f.go([(28, 120), (28, 91)])
    f.text(42, 111, "belongs to", "s q")
    for y, a, b, rows in [(124, "Design", "2 components, 2 work packages", [("HTTP server", ""), ("Shelf", "")]), (284, "Tests", "one for each criterion", [("TC-0002", "passed"), ("TC-0005", "passed")]),
                          (444, "Verdict", "one for the requirement", [("VR-REQ-002", "verified")])]:
        f.rect(52, y, 272, 60 + 38 * len(rows) + 2, "room")
        f.text(68, y + 27, a, "h")
        f.text(68, y + 48, b, "s q")
        for k, (c, d) in enumerate(rows):
            f.add(f'<path class="rule" d="M54,{y + 60 + 38 * k} H322"/>')
            f.text(68, y + 84 + 38 * k, c, "b")
            if d:
                f.text(308, y + 84 + 38 * k, d, "s q e")
    f.go([(326, 401), (344, 401), (344, 241), (327, 241)])


both("trace-req-002", "What belongs to requirement REQ-002",
     "Three things point to the requirement REQ-002, a tool that is already lent is refused. The design: two components and two work packages, Shelf and HTTP server. The tests: TC-0002 and TC-0005, both passed. The verdict: VR-REQ-002, verified. TC-0005 also points to the work package Shelf.",
     312, 556, trace_wide, trace_phone)

if __name__ == "__main__":
    for name, fig in MADE.items():
        (HERE / f"{name}.svg").write_text(fig.svg())

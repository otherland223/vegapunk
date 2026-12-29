"""The projects of the demo. Everything here is invented: the labs, the questions, the data, the numbers and the results.
No study took place, no program was built, and nothing here says anything about real cities, trains, agents or products.

Five labs, named by what they do: two for research, one for experiments, two for software. A project code is the first letter of its lab and a number.
A study: id, lab, title, short (its name in the drawings, 20 characters at most), stage, act (what happens there now), back (how often the review
sent it back, by stage), ago (its last work was that many days ago), cost (dollars), card (what the lab wrote about its question).
"""
LABS = [("city", "City Research Lab", "Studies everyday life in cities with open data."),
        ("transport", "Transport Research Lab", "Studies buses, trains and bikes with open data.")]
TRIALS = ("AI Agents Lab", "Runs experiments to find out what helps AI agents.")

OBJECTIONS = {   # what a review says when it sends a study back, by stage
    0: ["The question names no measure, so no result could answer it."],
    1: ["Two older studies asked nearly the same. The text does not say what is new here."],
    2: ["A fifth of the records have no date. The plan does not say what happens with them.", "The licence of the second data set is not named."],
    3: ["The two groups differ in more than the thing that is compared. The plan does not correct for it.", "The plan does not say which result would refute the idea."],
    5: ["The script drops rows with missing values and does not count them.", "The interval treats all days of one place as independent. They are not.", "The main number changes when one place is left out. The text does not say so."],
    6: ["The claim says that one thing causes the other. The data only show that both occur together."],
    7: ["The second calculation uses the same cleaning step as the first, so it cannot find an error in it."],
    9: ["The summary gives the result without its uncertainty.", "The limits are named in the appendix only. A reader of the first page misses them."],
}
SAME_PART = ["Only three of eleven numbers match in the second calculation.", "Five of eleven numbers match. The second calculation counts days on which the library was closed.",
             "Six of eleven numbers match. The two calculations use different limits for a rainy day.", "Seven of eleven numbers match. One branch is missing in the second calculation, without a reason.",
             "Eight of eleven numbers match. Renewed loans are counted in one calculation only.", "Nine of eleven numbers match. The two that do not are the ones that the main claim needs."]
SAME_OK = [3, 5, 6, 7, 8, 9]   # how many of the eleven numbers matched in each of these rounds
MORE_FOUND = ["The text calls two numbers equal that differ.", "The script does not say how it treats public holidays.", "One table has no unit.", "The number of days differs between the text and the table."]   # further serious objections of the same reviews

STUDIES = [
    dict(id="city-01", lab="city", title="Do libraries lend more books when it rains?", short="Rain and libraries", stage=5, act="limit", back={0: 1, 2: 2, 5: 6}, ago=0, cost=68, main=("extra_loans_a_day", 34, None, 11, 9),
         card=dict(summary="On a rainy day people may stay at home, or they may go to the library. The study asks which of the two shows in the number of loans.",
                   novelty="Libraries publish their loans by month. Nobody has put loans by day next to the weather.",
                   data="Loans by day of 12 library branches over three years, and the rain of the same days.",
                   power="With 12 branches the study can see a difference of 25 loans a day.",
                   unblocks="A yes would tell C02 to look at the weather as well."),
         about=[("Why it matters", "A library plans its staff weeks ahead. If rain brings more visitors, the forecast could help with that.")]),
    dict(id="city-02", lab="city", title="Are parks fuller on Fridays?", short="Parks on Fridays", stage=2, act="run", back={1: 1}, ago=0, cost=9,
         card=dict(summary="Many offices close early on Fridays. The study asks if that shows in the parks.",
                   novelty="Visitor counts exist for weekends. Fridays were never looked at alone.", data="Visitors by hour at the gates of 20 parks, over one year.",
                   power="Enough to tell 10 percent more visitors from none.", unblocks="It would show how well the counts at the gates can be used.")),
    dict(id="city-03", lab="city", title="Do market stalls close earlier in winter?", short="Markets in winter", stage=10, act="", back={1: 1, 3: 2, 5: 1, 9: 1}, ago=17, cost=96, evidence="strong",
         answer="Yes. Market stalls closed 48 minutes earlier in winter, and all three cities showed it.", why="The gap was nearly the same in each city, on weekdays and on Saturdays.",
         figure=dict(type="ci", lo=36, hi=60, pt=48, min=-90, max=90, ref=0, refLabel="no difference", left="later in winter", right="earlier in winter"), caption="How much earlier the stalls closed in winter, in minutes. The thick bar is the 95 percent confidence interval.",
         checknote="14 of 14 matched", main=("minutes_earlier", 48, 48, 14, 14),
         points=[("What was done", "The closing times of 186 stalls in three cities were compared between winter and summer."), ("What it does not say", "The data do not tell why. Cold, dark evenings or fewer customers could each be the reason.")],
         card=dict(summary="Markets have fixed hours, but many stalls pack up before the end. The study asks if they do so earlier in winter.", data="Closing times of 186 stalls on 40 market days in three cities.")),
    dict(id="city-04", lab="city", title="Do street musicians keep to one place?", short="Street musicians", stage=10, act="", back={2: 1, 5: 4, 7: 2}, ago=14, cost=81, evidence="weak", open=True,
         answer="Could not be tested. The counts cover one week, which is too short to tell a habit from chance.", why="Most musicians were seen only once in that week. A habit shows only over several weeks.", main=("share_of_musicians_who_came_back", 0.2, None, 6, 5),
         points=[("What was done", "900 sightings on 15 squares in one week were searched for musicians who came back."), ("What would help", "Counts over at least two months. None are open to use yet.")],
         card=dict(summary="Some street musicians seem to have a regular place. The study asks if that is so for most of them.", data="900 sightings of street musicians on 15 squares in one week. Each musician has a number instead of a name.")),
    dict(id="transport-01", lab="transport", title="Does rain make trains late?", short="Trains in the rain", stage=10, act="", back={2: 1, 3: 1, 5: 3, 7: 1, 9: 1}, ago=4, cost=112, evidence="moderate",
         answer="Yes. On rainy days trains came about one minute later than on dry days.", why="The gap stayed when days of the same month and weekday were compared. It got smaller, but did not vanish, when days with a storm were left out.",
         figure=dict(type="ci", lo=0.5, hi=1.3, pt=0.9, min=-2, max=2, ref=0, refLabel="no difference", left="earlier in rain", right="later in rain"), caption="Extra delay on rainy days, in minutes. The thick bar is the 95 percent confidence interval.",
         checknote="11 of 11 matched", main=("extra_delay_min", 0.9, 0.9, 11, 11), charts={"delay.png": "Mean delay by month: rainy days (solid line) and dry days (dashed line). Invented numbers."},
         points=[("What was done", "The arrivals of 60 train lines on 300 rainy days were compared with 300 dry days of the same month and weekday."),
                 ("What it means", "Someone who has to change trains on a rainy day should allow one minute more."),
                 ("What it does not say", "Rainy days are often windy and dark as well. The study cannot tell which of these delays the trains.")],
         card=dict(summary="Many passengers say that trains are late when it rains. The study asks if that is true, and by how much.",
                   novelty="Older work looks at storms and snow. Plain rain was only mentioned.", data="Arrival times of 60 train lines in one region over two years, and the rain of the same days.",
                   power="With 300 pairs of days the study can see a difference of 0.6 minutes.", unblocks="The method of pairs of days can be used again for T02 and T03."),
         about=[("Why it matters", "A minute decides if a passenger catches the next train. Who knows the usual delay can plan for it.")],
         dataset=dict(key="train-arrivals", id="Train arrivals of one region, two years", version="1.2", licence="CC BY 4.0", unit_column="day", units=600, mb=18),
         plan=dict(hypotheses=[("H1", "Trains are later on rainy days than on dry days of the same month and weekday.")], null="The labels rainy and dry are swapped at random within each pair of days, 10,000 times.",
                   refute="The interval of the difference includes zero, or the difference vanishes when days with a storm are left out.")),
    dict(id="transport-02", lab="transport", title="Are bike trips faster on streets with a bike lane?", short="Bike lane trips", stage=7, act="number", back={3: 1, 5: 2, 6: 1}, ago=0, cost=58, main=("minutes_saved", 4.2, 2.9, 9, 8),
         card=dict(summary="A bike lane should make a trip faster. The study asks how many minutes it saves on a trip of five kilometres.", novelty="Counts tell how many people use a lane. Their travel time was not compared before.",
                   data="840 bike trips on 42 routes of the same length, half of them with a bike lane.", power="Enough to see a difference of 3 minutes.", unblocks="Riders could choose a route by time and not only by length."),
         plan=dict(hypotheses=[("H1", "A trip of five kilometres takes at least 3 minutes less on a route with a bike lane.")], null="The labels with lane and without lane are swapped at random between the routes, 5,000 times.", refute="The mean time saved is below 3 minutes.")),
    dict(id="transport-03", lab="transport", title="Are buses later on Mondays?", short="Buses on Mondays", stage=8, act="run", back={3: 1, 5: 1, 7: 1}, ago=0, cost=47, main=("monday_delay_min", 0.4, 0.4, 10, 10),
         card=dict(summary="Monday mornings feel slower than other mornings. The study asks if the buses are later as well.", data="Arrival times of 25 bus lines in 100 weeks.", unblocks="It completes the picture that began with T01.")),
    dict(id="transport-04", lab="transport", title="Does a football match fill the trains all evening?", short="Trains after a match", stage=10, act="", back={2: 2, 5: 2, 6: 1}, ago=11, cost=88, evidence="weak",
         answer="No. Trains were fuller for about one hour after the match, not for the whole evening.", why="After that hour the trains were as full as on evenings without a match.",
         figure=dict(type="ci", lo=51, hi=73, pt=62, min=0, max=240, ref=180, refLabel="the whole evening", left="short", right="long"), caption="How long the trains were fuller than usual, in minutes.", checknote="8 of 9 matched", main=("minutes_fuller", 62, 62, 9, 8),
         points=[("What was done", "The passengers of 84 evenings with a match were compared with 84 evenings without one."), ("What it does not say", "All matches were in one city with one stadium. A larger stadium may fill the trains for longer.")],
         card=dict(summary="Passengers avoid the train on the evening of a match. The study asks how long that makes sense.", data="Passenger counts of 84 evenings with a match and 84 evenings without one.")),
    dict(id="transport-05", lab="transport", title="Do concerts fill the night buses?", short="Buses after concerts", stage=3, act="stop", back={2: 1, 3: 1}, ago=20, cost=14, replaced="T04", ended="Only nine concert evenings have passenger counts. T04 asks a similar question about football matches, and 84 evenings have counts.",
         card=dict(summary="The study wanted to know if night buses are fuller after a concert.", data="Passenger counts of nine concert evenings.")),
    dict(id="city-05", lab="city", title="Do cafes put out more chairs on sunny days?", short="Chairs in the sun", stage=1, act="run", back={0: 1}, ago=0, cost=4,
         card=dict(summary="Some cafes put chairs on the street. The study asks if there are more of them when the sun shines.",
                   novelty="Cities count the permits for chairs. Nobody has put the chairs of one day next to the weather.", data="Photos of 30 cafes on 60 days, and the hours of sun on the same days.",
                   power="With 30 cafes the study can see a difference of two chairs.", unblocks="It would show if photos can be used to count things on a street.")),
]

def memo(happened, ask, blocks, options, best, reason, nothing):   # the fields of a question, as the factory writes them (factory/core/points.py)
    return dict(happened=happened, question=f"{happened} {ask}", blocks=blocks, options=list(options), effects=options, recommendation=best, reason=reason, if_nothing=nothing)

ASKS = {   # the open questions: study -> hours it has waited, and the question. {run} is the run it is about.
    "city-01": (5, dict(action="revise_limit:5-analysis", short="Six reviews asked for changes at the analysis", default="stop the project", **memo(
        "AI reviewers asked for changes to the analysis six times in a row, so the study stopped to ask you. A second agent calculates every number again to find errors.", "Give C01 six more rounds, or stop it?", "All work on C01.",
        {"allow 6 more rounds": "The agents go on with the analysis. A round has cost about $5 so far. After six more objections you are asked again.", "stop the project": "The study ends here without a result. All records stay."},
        "allow 6 more rounds", "The number of serious objections fell from five to one, so the rounds do improve the work.", "The study waits. It costs nothing, and nothing is lost."))),
    "transport-02": (31, dict(action="carried_primary:{run}", short="The main number did not match", default="stop the project", **memo(
        "The main number of the study is not certain. The analysis says that a bike lane saves 4.2 minutes, a second calculation by another agent says 2.9.", "Go on with T02 without this number, or stop it?", "The last steps of T02: the check, the report and its review.",
        {"carry it as a tag": "The study goes on. Its report says that this number was not confirmed, and no claim may use it. The steps that are left cost about $27 in T01.", "stop the project": "The study ends here without a report. All records stay."},
        "carry it as a tag", "The other eight of nine numbers matched, and the report can still use them. Stop if the study has no value for you without the main number.", "The study waits. It costs nothing, and nothing is lost."))),
    "agents-03": (2, dict(action="infra_stop:sums:alone", short="Test runs failed for technical reasons", default="stop", design_id="sums", cell="alone", infra_failures=7, **memo(
        "Seven of the 40 test runs without a calculator failed for a technical reason: the connection was closed. The experiment pauses when more than 10 percent fail.", "Go on with A03, or stop it?", "The 38 test runs of A03 that still wait.",
        {"resume": "The 38 waiting runs go on, for about $6. You are asked again when one more run fails like this.", "stop": "The waiting runs are cancelled. Finished results stay."},
        "", "All seven failed within a few minutes. The program does not know if the connection works again, so look at that first.", "No test run starts, and no money is spent."))),
}

TESTS = [   # projects that run their own tests. designs: id, small test?, runs, done, solved out of the done ones by setting
    dict(id="agents-01", title="Do agents make fewer errors with a plan?", short="Agents with a plan", ago=9, status="active", back=1,
         designs=[("first", True, 20, {"plan": (8, 10), "none": (5, 10)}), ("main", False, 240, {"plan": (101, 120), "none": (84, 120)})],
         answer="Yes. Agents that wrote a plan first solved 101 of 120 tasks, agents without a plan 84 of 120.", labels={"plan": "With a plan", "none": "Without a plan"}, why="The plan helped most in tasks with more than ten steps.", compare="Share of solved tasks when the agent writes a plan first, against the same tasks without a plan."),
    dict(id="agents-02", title="Do two agents solve more tasks than one?", short="Agents in pairs", ago=0, status="active", back=2, act="sign",
         designs=[("first", True, 28, {"pair": (11, 14), "alone": (9, 14)}), ("main", False, 180, {})], labels={}, answer="", compare="Share of solved tasks when two agents work together, against one agent alone."),
    dict(id="agents-03", title="Do agents need a calculator for sums?", short="Agents and sums", ago=0, status="paused_infra", back=0,
         designs=[("sums", False, 120, {"calculator": (34, 42), "alone": (24, 33)})], labels={}, answer="", compare="Share of right sums with a calculator, against the same sums without one."),
    dict(id="agents-04", title="Does asking an agent twice find more mistakes?", short="Asking twice", ago=0, status="active", back=1, act="run",
         designs=[("first", True, 36, {"once": (6, 10), "twice": (8, 11)})], labels={}, answer="", compare="Share of texts in which the mistake is found when the agent is asked twice, against once."),
]

# The start of a main study waits for the owner: project, plan, and the words of the question with an estimate from the small test.
START = ("agents-02", "main", dict(title="Start the main study of A02?", text="The plan has 180 runs and the AI reviewer accepted it. The small test ran 28 and cost about $0.15 for each.", start="These 50 runs will cost about $8, going by the small test, and all 180 about $27."))
# How a run can fail before the next try works: kind, message, and the part of the cost that was lost.
BREAKS = [("infra", "URLError: the connection was closed", 0.15), ("budget", "error_max_turns", 0.4), ("check", "structured output missing", 0.35), ("infra", "usage limit reached", 0.2)]
UNKNOWN = {("transport-01", 8), ("city-01", 6), ("web-02", 4)}   # tries whose cost the ledger never learned, because the computer was restarted: project and step

# The software labs, with a ledger of their own as in a real factory. packs: work packages as (what, tests, tests that pass).
# tests None: the package is not built yet. pass None: it is built, but the check of all tests has not run yet.
# A software lab works on one project at a time (MAX_ACTIVE_PER_LAB in factory/packs/software/pack.py). So each lab here has one open project, and the
# others came before it, one after the other: `ago` leaves room for each. cp/test/demo.test.ts checks this.
SOFT = [("web", "Web Apps Lab", "Builds small web apps for clubs and shops."), ("dev", "Developer Tools Lab", "Builds small tools for programmers.")]
PROGRAMS = [
    dict(id="web-01", lab="web", title="An invoice app for small shops", short="Invoice app", stage=6, act="", back={1: 1, 2: 1, 3: 3, 4: 1}, ago=13, cost=138,
         card=dict(summary="A shop owner enters what was sold, and the app makes the invoice with all sums and the tax.", users="Owners of small shops.",
                   done_when="It makes the right invoice for each of twelve sample orders."),
         packs=[("Store customers and items", 14, 14), ("Work out the sums and the tax", 31, 31), ("The invoice page and its PDF", 22, 22)],
         answer="Released. It makes the right invoice for all twelve sample orders.", why="All 67 tests pass, and each of the 18 requirements has at least one.",
         points=[("What it does", "It stores customers and items, works out the sums and the tax, and saves each invoice as a PDF."), ("What it does not do", "It does not send the invoice. The shop owner has to do that.")]),
    dict(id="web-02", lab="web", title="A booking page for a sports club", short="Club booking page", stage=3, act="ask", back={0: 1, 2: 2}, ago=0, cost=81,
         card=dict(summary="Members see which tennis courts are free and book one for an hour. Today the club does this by phone.", users="Members of a sports club.", done_when="A member books a court in under a minute, and no court is ever booked twice."),
         packs=[("Courts and opening hours", 18, 18), ("Make and cancel a booking", 26, 24), ("The page with the free courts", 21, 21)]),
    dict(id="web-03", lab="web", title="A service that checks if a password is strong", short="Password check", stage=6, act="", back={0: 1, 3: 1}, ago=5, cost=94,
         card=dict(summary="Other apps send a new password to this service and learn if it is easy to guess. The service stores nothing.", users="Other apps of a club or a shop.", done_when="It gives the right answer for 200 sample passwords and leaves none of them in a file."),
         packs=[("Judge a password", 24, 24), ("The address that other apps call", 17, 17)],
         answer="Released. It gives the right answer for all 200 sample passwords.", why="All 41 tests pass, and each of the 12 requirements has at least one. No sample password was found in a file.",
         points=[("What it does", "It says if a password is easy to guess, and why."), ("What it does not do", "It does not know if a password was stolen from another site.")]),
    dict(id="web-04", lab="web", title="A stock list for a corner shop", short="Shop stock list", stage=1, act="stop", back={0: 1, 1: 2}, ago=10, cost=21,
         ended="The till of the shop already counts what is sold. This list would need the same numbers typed in a second time, and two designs found no way around that.",
         card=dict(summary="A list of all goods on the shelves. It says what has to be ordered before it runs out.", users="People who work in a corner shop.", done_when="It names the right goods for each of eight sample weeks.")),
    dict(id="dev-01", lab="dev", title="A log viewer that shows errors first", short="Log viewer", stage=6, act="", back={2: 1, 3: 2, 5: 1}, ago=11, cost=117,
         card=dict(summary="Programs write long log files. This viewer opens one and puts the errors at the top.", users="Programmers who look for the cause of a fault.", done_when="It finds the marked error in each of ten sample logs."),
         packs=[("Read a log file", 19, 19), ("Find and sort the errors", 27, 27), ("The page with the list", 16, 16)],
         answer="Released. It finds the marked error in all ten sample logs.", why="All 62 tests pass, and each of the 15 requirements has at least one.",
         points=[("What it does", "It opens a log file, puts the errors at the top and shows the lines around each one."), ("What it does not do", "It reads files on the same computer only. It does not watch a running program.")]),
    dict(id="dev-02", lab="dev", title="A tool that finds unused code", short="Unused code finder", stage=2, act="stop", back={1: 1, 2: 1}, ago=8, cost=24,
         ended="A free tool finds the same 30 unused parts in the sample program. There is no reason to build a second one.",
         card=dict(summary="Old programs hold parts that nothing uses any more. This tool lists them, so that somebody can delete them.", users="Programmers who look after an old program.", done_when="It finds all 30 unused parts in a sample program and names no part that is in use."),
         packs=[("Read the source files", None, None), ("Follow who uses what", None, None), ("Write the list", None, None)]),
    dict(id="dev-03", lab="dev", title="A tool that finds broken links in documents", short="Broken link finder", stage=6, act="", back={3: 1, 4: 1}, ago=3, cost=106,
         card=dict(summary="Documents point to pages and files that move or vanish. This tool names each link that leads nowhere.", users="People who write manuals.", done_when="It finds all 25 broken links in a sample manual."),
         packs=[("Find the links in a document", 21, 21), ("Test each link", 18, 18)],
         answer="Released. It finds all 25 broken links in the sample manual.", why="All 39 tests pass, and each of the 11 requirements has at least one.",
         points=[("What it does", "It reads a document, opens each link in it and names the ones that lead nowhere."), ("What it does not do", "It does not repair a link. The writer of the document has to do that.")]),
    dict(id="dev-04", lab="dev", title="A tool that writes release notes", short="Release notes tool", stage=3, act="run", back={1: 1}, ago=0, cost=44,
         card=dict(summary="With each new version somebody has to write down what changed. This tool makes a first draft from the history of the code.", users="Programmers who publish a new version.", done_when="Its draft names every change of five sample versions."),
         packs=[("Read the history of the code", 12, None), ("Sort the changes by kind", 15, None), ("Write the draft", None, None)]),
]
SOFT_OBJECTIONS = {
    0: ["Two requirements say the opposite about an empty list."], 1: ["Two parts of the program both write the same list. One of them must own it.", "The design needs numbers that nobody has. It does not say who types them in."],
    2: ["No test covers an empty input.", "One test can never fail, whatever the program does."],
    3: ["The program stops at a wrong input. The requirement asks for a message.", "The same rule is written in two places, and the two can come to differ.", "The page loads a font from another server. A requirement forbids that."],
    4: ["One requirement was checked by reading only. It asks for a test."], 5: ["The start command is missing in the instructions."],
}
# A question of the software team. Its text, options and recommendation are the ones that stuck_point() in factory/packs/software/pack.py
# writes: that team does not explain its choices, so the demo does not either. Only the two failing tests are invented.
FAILURES = [("REQ-014 two members book the same court in the same second: only one booking is kept", "expected 1 booking, found 2"),
            ("REQ-015 the second member is told that the court is taken", "expected the text \"This court is taken\", found \"Booked\"")]
MORE = "one more fix round with this evidence"
# A question of an author that rated its own risk too low: the program raises it from 1 to 3 (CLASS_FLOOR in factory/core/hips.py)
SOFT_LOW = {"type": "decision", "class": "security", "importance": 1, "action": "hip", "raised_by": "designer", "blocking": False, "blocks": [],
    "short": "Who may see the names of members in the list of bookings?",
    "question": "The brief does not say who may see which member has booked a court. The design shows the names only after signing in.",
    "evidence": [{"locator": "docs/requirements.sdoc", "note": "No requirement says who may read the names."}],
    "options": ["only members who are signed in", "everybody"], "do_nothing_option": "only members who are signed in",
    "recommendation": "only members who are signed in", "default": "only members who are signed in", "assumed": "only members who are signed in"}
SOFT_ASK = ("web-02", 3, {"class": "plan", "importance": 3, "action": "stuck", "stage": "3-build", "failures": [n for n, _ in FAILURES],
    "short": "A booking page for a sports club: 2 failure(s) survived 2 fix rounds at 3-build",
    "question": "These failures are the same in the last 3 checks of 3-build. Which stage owns them: one more fix round (the implementer gets this evidence), "
                "the tests (a test is wrong, flaky or not feasible), or the design (the design cannot meet it)?",
    "evidence": [{"locator": "ledger records green_check/focus_check at 3-build (newest 3)", "note": "\n".join(f"{n}: {m}" for n, m in FAILURES)}],
    "options": [MORE, "reopen the tests stage", "reopen the design stage", "stop the project"], "do_nothing_option": "stop the project",
    "recommendation": MORE, "default": "stop the project", "blocks": ["3-build"]})

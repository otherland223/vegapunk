"""The studies of the demo. Everything here is invented: the labs, the questions, the data, the numbers and the results.
No study took place, and nothing here says anything about real plants, ships, kites or programs.

A study: id, lab, title, short (its name in the drawings), stage, act (what happens there now), back (how often the review sent it back,
by stage), ago (its last work was that many days ago), cost (dollars), card (what the lab wrote about its question).
"""
LABS = [("moss", "Moss Lab", "Plants that grow on walls"), ("light", "Lighthouse Lab", "Signals over water"), ("kite", "Kite Lab", "Wind near the ground")]
TRIALS = ("Reader Lab", "How a program reads long texts")

OBJECTIONS = {   # what a review says when it sends a study back, by stage
    0: ["The question names no measure, so no result could answer it."],
    1: ["Two older studies asked nearly the same. The text does not say what is new here."],
    2: ["A fifth of the records have no date. The plan does not say what happens with them.", "The licence of the second data set is not named."],
    3: ["The two groups differ in age. Age alone could give the expected result.", "The plan does not say which result would refute the idea."],
    5: ["The script drops rows with missing values and does not count them.", "The interval treats all plants of one wall as independent. They are not.", "The main number changes when one site is left out. The text does not say so."],
    6: ["The claim says that one thing causes the other. The data only show that both occur together."],
    7: ["The second calculation uses the same cleaning step as the first, so it cannot find an error in it."],
    9: ["The summary gives the result without its uncertainty.", "The limits are named in the appendix only. A reader of the first page misses them."],
}
SAME_PART = ["Two numbers differ in the third digit, and the text calls them equal.", "The second calculation counts the first hour after dusk, the first one does not.",
             "The second calculation now starts from the raw files, but it leaves out sensor 14 without a reason.", "Nine of eleven numbers match. The two that do not are the ones the main claim needs."]

STUDIES = [
    dict(id="moss-01", lab="moss", title="Does moss keep time in the dark?", short="Moss in the dark", stage=5, act="limit", back={0: 1, 2: 3, 5: 4}, ago=0, cost=52, main=("night_rhythm", 0.34, None, 11, 9),
         card=dict(summary="Moss on a wall opens in the morning and closes in the evening. The study asks if it goes on doing so when the light never changes.",
                   novelty="Clocks are well known in flowering plants. For moss there are only short recordings of a day or two.",
                   data="Recordings of 38 moss cushions, one picture every ten minutes over nine days, the last six of them in the dark.",
                   power="With 38 cushions the study can see a daily rhythm that is at least a third as strong as the one in daylight.",
                   unblocks="A yes would let M02 use pictures that were taken at night."),
         about=[("Why it matters", "If moss has a clock of its own, a picture shows its state only together with the hour. Many photo studies of moss do not note the hour.")]),
    dict(id="moss-02", lab="moss", title="Can a phone photo measure shade?", short="Shade from photos", stage=2, act="run", back={1: 1}, ago=0, cost=9,
         card=dict(summary="A light meter costs more than most gardeners would pay. The study asks how close a phone photo of a white card comes.",
                   novelty="Photo methods exist for tree crowns seen from below. None was tested for walls.", data="1,240 pairs of a photo and a meter reading from 31 gardens.",
                   power="Enough to tell an error of 10 percent from one of 15 percent.", unblocks="A cheap measure of shade would help M03 and M05.")),
    dict(id="moss-03", lab="moss", title="Do ferns grow more slowly on north walls?", short="Ferns on north walls", stage=10, act="", back={2: 1, 3: 1, 5: 3, 7: 1, 9: 1}, ago=4, cost=112, evidence="moderate",
         answer="Yes. Ferns on north walls grew about a fifth more slowly than ferns on south walls.", why="The gap stayed when walls of the same age and height were compared. It got smaller, but did not vanish, when watered walls were left out.",
         figure=dict(type="ci", lo=-1.3, hi=-0.5, pt=-0.9, min=-2, max=1, ref=0, refLabel="no difference", left="slower on north walls", right="faster on north walls"), caption="Difference in growth, in millimetres a month. The thick bar holds the true value with 95 percent certainty.",
         checknote="11 of 11 matched", main=("growth_gap_mm", -0.9, -0.9, 11, 11),
         points=[("What was done", "412 ferns on 96 garden walls were measured each month for two years. Walls of the same age and height were compared in pairs."),
                 ("What it means", "Someone who plants a north wall should plan for about four months more for every fifteen."),
                 ("What it does not say", "The study did not measure light. Cold, damp or less light could each be the reason.")],
         card=dict(summary="Ferns are often planted on north walls, because they burn less there. The study asks what that costs in growth.",
                   novelty="Older work compares ferns in pots. Walls were only described, not measured.", data="412 ferns on 96 garden walls, measured each month for two years.",
                   power="With 96 walls the study can see a difference of 0.6 millimetres a month.", unblocks="The result tells M05 which walls it can compare."),
         about=[("Why it matters", "A green wall cools a house. Who plants one wants to know how long it takes, and most of the free walls face north.")],
         dataset=dict(key="garden-walls", id="Garden walls, two years", version="1.2", licence="CC BY 4.0", unit_column="fern_id", units=412, mb=18),
         plan=dict(hypotheses=[("H1", "Ferns on north walls grow more slowly than ferns on south walls of the same age and height.")], null="The labels north and south are swapped at random within each pair of walls, 10,000 times.",
                   refute="The interval of the difference includes zero, or the difference vanishes when watered walls are left out.")),
    dict(id="moss-04", lab="moss", title="Does lichen follow rain or warmth?", short="Lichen and weather", stage=0, act="queued", back={}, ago=0, cost=1,
         card=dict(summary="Lichen grows so slowly that most people never see it change. The study asks which part of the weather sets its pace.", data="Yearly photos of 60 gravestones over 25 years.")),
    dict(id="moss-05", lab="moss", title="Do leaves lean towards street lamps?", short="Leaves and lamps", stage=7, act="number", back={3: 1, 5: 2, 6: 1}, ago=0, cost=58, main=("lean_degrees", 4.2, 2.9, 9, 8),
         card=dict(summary="Ivy on lit streets seems to turn towards the lamps. The study asks if that can be measured.", novelty="Night light is well studied for trees. Ivy on walls was not measured before.",
                   data="Leaf angles of 840 ivy leaves on 42 walls, half of them next to a lamp.", power="Enough to see a lean of 3 degrees.", unblocks="Gardeners could choose plants for lit streets."),
         plan=dict(hypotheses=[("H1", "Leaves within five metres of a lamp lean towards it by at least 3 degrees.")], null="The lamps are moved to a random other wall, 5,000 times.", refute="The mean lean is below 3 degrees.")),
    dict(id="light-01", lab="light", title="Are two short flashes read faster than one long flash?", short="Two short flashes", stage=10, act="", back={1: 1, 3: 2, 5: 1, 9: 1}, ago=17, cost=96, evidence="strong",
         answer="Yes. Two short flashes were named 0.8 seconds sooner, and three separate groups of sailors showed it.", why="The gap was nearly the same in all three groups, by day and by night.",
         figure=dict(type="ci", lo=0.6, hi=1.0, pt=0.8, min=-1.5, max=1.5, ref=0, refLabel="no difference", left="long flash faster", right="short flashes faster"), caption="Time saved, in seconds.", checknote="14 of 14 matched", main=("seconds_saved", 0.8, 0.8, 14, 14),
         points=[("What was done", "186 sailors named the light they saw on a screen, 40 times each."), ("What it does not say", "A screen in a room is not the sea. Rain, waves and tiredness were not part of it.")],
         card=dict(summary="Each lighthouse has its own rhythm. The study asks which kind of rhythm is read sooner.", data="7,440 answers of 186 sailors in three harbours.")),
    dict(id="light-02", lab="light", title="Does fog halve the range of a light?", short="Range in fog", stage=10, act="", back={2: 2, 5: 2, 6: 1}, ago=11, cost=88, evidence="moderate",
         answer="No. Fog took about a third of the range, and only thick fog took half.", why="Most rules of thumb come from thick fog. That was only one foggy night in nine.",
         figure=dict(type="ci", lo=28, hi=39, pt=33, min=0, max=60, ref=50, refLabel="half the range", left="nothing lost", right="more lost"), caption="Range lost in fog, in percent.", checknote="8 of 9 matched", main=("range_lost_pct", 33, 33, 9, 8),
         points=[("What was done", "Reports of 2,300 ships were matched with the fog readings of the same hour."), ("What it does not say", "Ships that saw no light at all rarely wrote that down.")],
         card=dict(summary="Pilots learn that fog halves the range of a light. The study asks if the logs agree.", data="2,300 ship reports and hourly fog readings of six stations.")),
    dict(id="light-03", lab="light", title="Is a slow light easier to recognise?", short="Slow lights", stage=8, act="run", back={3: 1, 5: 1, 7: 1}, ago=0, cost=47, main=("share_correct", 0.86, 0.86, 10, 10),
         card=dict(summary="A slow rhythm is easier to count, but it takes longer to see it once. The study asks which of the two counts for more.", data="The answers of 186 sailors from L01.", unblocks="It completes the advice that began with L01.")),
    dict(id="light-04", lab="light", title="Do keepers’ logs agree with the weather station?", short="Logs and weather", stage=10, act="", back={2: 3, 5: 1}, ago=7, cost=51, evidence="weak",
         answer="Mostly. Four of five storms are in both, but the keepers wrote down small storms less and less often.", why="The logs of only two lighthouses were complete enough to compare.", checknote="7 of 7 matched", main=("storms_in_both", 0.81, 0.81, 7, 7),
         points=[("What was done", "31 years of log books were compared with the station nearby."), ("What it means", "Old logs can be used for large storms, not for small ones.")],
         card=dict(summary="Log books reach back further than weather stations. The study asks how far they can be trusted.", data="31 years of log books from two lighthouses.")),
    dict(id="light-05", lab="light", title="Can log books tell how windy a year was?", short="Wind from log books", stage=3, act="stop", back={2: 1, 3: 1}, ago=20, cost=14, replaced="L04",
         card=dict(summary="The study wanted to read the wind of a whole year out of log books.", data="Log books of two lighthouses.")),
    dict(id="kite-01", lab="kite", title="Do tails make a kite steadier?", short="Kite tails", stage=10, act="", back={0: 1, 3: 1, 5: 2, 9: 2}, ago=2, cost=73, evidence="moderate",
         answer="Yes. A tail as long as the kite cut the sway by about half. A longer tail added nothing.", why="The effect was there in light and in strong wind, but the study flew only one shape of kite.",
         figure=dict(type="step", min=0, max=40, ref=20, refLabel="half", left="steady", right="sways a lot", **{"from": 34, "to": 16, "fromLabel": "no tail", "toLabel": "with tail"}), caption="Sway in degrees.", checknote="12 of 12 matched", main=("sway_ratio", 0.47, 0.47, 12, 12),
         points=[("What was done", "One kite flew 240 times with five tails of different length."), ("What it does not say", "Other shapes may behave in another way.")],
         card=dict(summary="Everyone ties a tail to a kite. The study asks how long it has to be.", data="240 flights with a motion sensor on the kite.")),
    dict(id="kite-02", lab="kite", title="Which wind meter do hedges confuse least?", short="Meters near hedges", stage=4, act="queued", back={3: 1}, ago=0, cost=17,
         card=dict(summary="Behind a hedge the wind turns in circles. The study asks which kind of meter still gives a fair value.", data="Three meters side by side, 50 days, four distances from a hedge.")),
    dict(id="kite-03", lab="kite", title="Can a flag tell the wind speed?", short="Flags as wind meters", stage=6, act="run", back={2: 1, 5: 2}, ago=0, cost=39, main=("error_m_per_s", 1.1, 1.1, 8, 8),
         card=dict(summary="Flags stand everywhere and cameras see them. The study asks how well a film of a flag tells the speed of the wind.", data="600 short films of one flag with a meter beside it.", unblocks="It would give K02 a fourth way to measure.")),
    dict(id="kite-04", lab="kite", title="Do gusts come in groups?", short="Gusts in groups", stage=10, act="", back={2: 1, 5: 4, 7: 2}, ago=14, cost=81, evidence="weak", open=True,
         answer="Could not be tested. The recordings are too short to tell groups of gusts from chance.", why="A recording lasts ten minutes. Groups that are longer than that cannot be seen in it.", main=("group_score", 1.2, None, 6, 5),
         points=[("What was done", "900 recordings of ten minutes were searched for groups of gusts."), ("What would help", "Recordings of at least two hours. None are open to use yet.")],
         card=dict(summary="Sailors say that gusts come in threes. The study asks if they come in groups at all.", data="900 wind recordings of ten minutes each.")),
]

def memo(happened, ask, blocks, options, best, reason, nothing):   # the fields of a question, as the factory writes them (factory/core/points.py)
    return dict(happened=happened, question=f"{happened} {ask}", blocks=blocks, options=list(options), effects=options, recommendation=best, reason=reason, if_nothing=nothing)

ASKS = {   # the open questions: study -> hours it has waited, and the question. {run} is the run it is about.
    "moss-01": (5, dict(action="revise_limit:5-analysis", short="Four reviews asked for changes at the analysis", default="stop the project", **memo(
        "Four reviews in a row asked for changes at the analysis. All four name the second calculation. In the last one, nine of eleven numbers matched.", "Give M01 four more rounds, or stop it?", "All work on M01, and M02 needs its answer.",
        {"allow 4 more rounds": "The study goes on. After four more objections you are asked again. A round has cost about $4.", "stop the project": "The study ends here without a result. All records stay."},
        "allow 4 more rounds", "Each round matched more numbers than the one before: four, six, seven, nine.", "The study waits. Nothing is lost."))),
    "moss-05": (31, dict(action="carried_primary:{run}", short="The main number did not match", default="carry it as a tag", **memo(
        "The main number did not pass its second calculation. The analysis says that leaves lean 4.2 degrees towards a lamp, the second calculation says 2.9.", "Go on with M05 and mark the number, or stop it?", "The check of M05 and its report.",
        {"carry it as a tag": "The study goes on. The report marks the number, and no claim may rest on it.", "stop the project": "The study ends here without a result. All records stay."},
        "carry it as a tag", "The other eight of nine numbers matched and do not depend on this one.", "The study waits. Nothing is lost."))),
    "read-03": (2, dict(action="infra_stop:digits:words", short="Test runs failed for technical reasons", default="stop", design_id="digits", cell="words", infra_failures=7, **memo(
        "Seven of 40 test runs with number words failed for technical reasons. The study pauses above 10 percent.", "Go on with T03, or stop it?", "The 38 test runs of T03 that still wait.",
        {"resume": "The waiting runs go on. You are asked again when one more fails like this.", "stop": "Cancels the waiting runs. Finished results stay."},
        "", "All seven failed in the same hour, when the connection was down. The program cannot tell if that is repaired.", "No test run starts, and no money is spent."))),
}

TESTS = [   # studies that run their own tests. designs: id, small test?, runs, done, solved out of the done ones by setting
    dict(id="read-01", title="Does a summary at the top help a reader program?", short="Summary at the top", ago=9, status="active", back=1,
         designs=[("first", True, 20, {"with": (8, 10), "without": (5, 10)}), ("main", False, 240, {"with": (101, 120), "without": (84, 120)})],
         answer="Yes. With a summary at the top it solved 101 of 120 tasks, without one 84 of 120.", labels={"with": "With a summary", "without": "Without"}, why="The help was largest for texts of more than twenty pages.", compare="Share of solved tasks with a summary at the top, against the same texts without one."),
    dict(id="read-02", title="Is a long text easier to use in small parts?", short="Text in small parts", ago=0, status="active", back=2, act="sign",
         designs=[("first", True, 28, {"parts": (11, 14), "whole": (9, 14)}), ("main", False, 180, {})], labels={}, answer="", compare="Share of solved tasks with the text in parts, against the whole text at once."),
    dict(id="read-03", title="Digits or number words: which are read with fewer errors?", short="Digits or words", ago=0, status="paused_infra", back=0,
         designs=[("digits", False, 120, {"digits": (34, 42), "words": (24, 33)})], labels={}, answer="", compare="Share of right answers from texts with digits, against the same texts with number words."),
    dict(id="read-04", title="Does asking twice find more mistakes?", short="Asking twice", ago=0, status="active", back=1, act="run",
         designs=[("first", True, 36, {"once": (6, 10), "twice": (8, 11)})], labels={}, answer="", compare="Mistakes found when the same question is asked twice, against once."),
]

# The software lab, with a ledger of its own as in a real factory. packs: work packages as (what, tests, tests that pass), None: not built yet
SOFT = ("work", "Workshop Lab", "Small programs for garden and harbour")
PROGRAMS = [
    dict(id="work-01", title="A watering plan for a balcony", short="Watering plan", stage=6, act="", back={1: 1, 2: 1, 3: 3, 4: 1}, ago=6, cost=138,
         card=dict(summary="A small program that says which pot needs water today. It knows the weather of the last days and how large each pot is.", users="People with more pots than time.",
                   done_when="It names the right pots for each of twelve recorded weeks."),
         packs=[("Read the weather file", 14, 14), ("Work out the water of each pot", 31, 31), ("The page with the list for today", 22, 22)],
         answer="Released. It names the right pots for all twelve recorded weeks.", why="All 67 tests pass, and each of the 18 requirements has at least one.",
         points=[("What it does", "It reads a weather file and a list of pots, and shows one page with the pots to water."), ("What it does not do", "It does not fetch the weather by itself. Somebody has to save the file.")]),
    dict(id="work-02", title="A tide clock for the harbour wall", short="Tide clock", stage=3, act="ask", back={0: 1, 2: 2, 3: 3}, ago=0, cost=81,
         card=dict(summary="A clock that shows the time to the next high water. It has to go on working when the network is down.", users="Fishers and swimmers.", done_when="It is never more than five minutes off in a year of tables."),
         packs=[("Read the tide tables", 18, 18), ("Work out the next high water", 26, 24), ("The clock face", None, None)]),
    dict(id="work-03", title="Labels for seed bags", short="Seed labels", stage=3, act="run", back={1: 1, 3: 1}, ago=0, cost=44,
         card=dict(summary="A program that prints a label for each bag of seeds, with the name, the year and when to sow.", users="Seed swaps.", done_when="Sixty labels come out on four sheets, and none is cut off."),
         packs=[("Read the seed list", 12, 12), ("Place the labels on the sheet", None, None)]),
    dict(id="work-04", title="A log book for kite days", short="Kite log book", stage=0, act="queued", back={}, ago=0, cost=2,
         card=dict(summary="A page to write down wind, kite and tail after each day. The Kite Lab now keeps this on paper.", users="Kite clubs.", done_when="A day is entered in under a minute.")),
]
SOFT_OBJECTIONS = {
    0: ["Two requirements say the opposite about a missing table."], 1: ["The page and the calculation both own the list of pots. One of them must."],
    2: ["No test covers a file with an empty line.", "The test for the change to winter time can never fail."],
    3: ["The program stops when the file is missing. The requirement asks for a message.", "A time is rounded twice, so it can be one minute off.", "The page loads a font from outside, but it has to work without a network."],
    4: ["One requirement was checked by reading only. It asks for a test."], 5: ["The start command is missing in the instructions."],
}
SOFT_ASK = ("work-02", 3, dict(action="stuck", importance=3, short="The same two tests failed three times",   # as the software team writes a question
    question="The same two tests failed in the last three checks of the build. Both read the night when the clocks change. Which stage has to repair this?",
    evidence=[{"locator": "tests/tide.test.ts", "note": "Both tests expect 23 hours for that night in autumn. It has 25."}], blocks="The build of W02. The clock face waits for it.",
    options=["one more fix round with this evidence", "reopen the tests stage", "reopen the design stage", "stop the project"],
    recommendation="reopen the tests stage", do_nothing_option="stop the project", default="stop the project"))

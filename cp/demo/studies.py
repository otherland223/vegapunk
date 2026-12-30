"""The projects of the demo. Everything here is invented: the labs, the questions, the data, the numbers and the results.
No study took place, no program was built, and nothing here says anything about the real climate, real genes, agents or products.

Five labs, named by what they do: two for research, one for experiments, two for software. A project code is the first letter of its lab and a number.
A study: id, lab, title, short (its name in the drawings, 20 characters at most), stage, act (what happens there now), back (how often the review
sent it back, by stage), ago (its last work was that many days ago), cost (dollars), card (what the lab wrote about its question).
"""
LABS = [("climate", "Climate Lab", "Studies weather, water and ice with open data."),
        ("genomics", "Genomics Lab", "Studies the genes of plants with open data.")]
TRIALS = ("AI Agents Lab", "Runs experiments to find out what helps AI agents.")

OBJECTIONS = {   # what a review says when it sends a study back, by stage
    0: ["The question names no measure, so no result could answer it."],
    1: ["Two older studies asked nearly the same. The text does not say what is new here."],
    2: ["A fifth of the records have no date. The plan does not say what happens with them.", "The licence of the second data set is not named."],
    3: ["The two groups differ in more than the thing that is compared. The plan does not correct for it.", "The plan does not say which result would refute the idea."],
    5: ["The script drops rows with missing values and does not count them.", "The interval treats all values of one group as independent. They are not.", "The main number changes when one group is left out. The text does not say so."],
    6: ["The claim says that one thing causes the other. The data only show that both occur together."],
    7: ["The second calculation uses the same cleaning step as the first, so it cannot find an error in it."],
    9: ["The summary gives the result without its uncertainty.", "The limits are named in the appendix only. A reader of the first page misses them."],
}
SAME_PART = ["Only three of eleven numbers match in the second calculation.", "Five of eleven numbers match. The second calculation counts days on which a station was down.",
             "Six of eleven numbers match. The two calculations use different limits for a heat wave.", "Seven of eleven numbers match. One station is missing in the second calculation, without a reason.",
             "Eight of eleven numbers match. Heat waves that cross a month count twice in one calculation.", "Nine of eleven numbers match. The two that do not are the ones that the main claim needs."]
SAME_OK = [3, 5, 6, 7, 8, 9]   # how many of the eleven numbers matched in each of these rounds
MORE_FOUND = ["The text calls two numbers equal that differ.", "The script does not say how it treats days without a value.", "One table has no unit.", "The number of days differs between the text and the table."]   # further serious objections of the same reviews

STUDIES = [
    dict(id="climate-01", lab="climate", title="Do heat waves last longer over dry soil?", short="Heat and dry soil", stage=5, act="limit", back={0: 1, 2: 2, 5: 6}, ago=0, cost=68, main=("extra_hours", 34, None, 11, 9),
         card=dict(summary="Dry soil cannot cool the air by evaporation. The study asks if heat waves that begin over dry soil last longer.",
                   novelty="Older work compares whole summers. It does not follow single heat waves from their first day.",
                   data="Air temperature and soil moisture by hour at 12 weather stations over 30 years.",
                   power="With 12 stations the study can see a difference of 25 hours.",
                   unblocks="A yes would tell C02 to look at the soil as well."),
         about=[("Why it matters", "Soil moisture is known days ahead. If it tells how long a heat wave will last, a warning can say so earlier.")]),
    dict(id="climate-02", lab="climate", title="Do clouds form earlier over forests?", short="Clouds over forests", stage=2, act="run", back={1: 1}, ago=0, cost=9,
         card=dict(summary="Forests give off more water than fields. The study asks if clouds appear above them earlier in the day.",
                   novelty="Cloud counts exist for whole regions. Forests were not looked at alone.", data="Satellite images by hour of 20 forests and the fields beside them, over one year.",
                   power="Enough to tell a difference of 20 minutes from none.", unblocks="It would show how well the hourly images can be used.")),
    dict(id="climate-03", lab="climate", title="Does snow melt earlier after a dusty winter?", short="Dust and snow melt", stage=10, act="", back={1: 1, 3: 2, 5: 1, 9: 1}, ago=17, cost=96, evidence="strong",
         answer="Yes. After a dusty winter the snow was gone 48 hours earlier, and all three mountain ranges showed it.", why="The gap was nearly the same in each range, on north slopes and on south slopes.",
         figure=dict(type="ci", lo=36, hi=60, pt=48, min=-90, max=90, ref=0, refLabel="no difference", left="later after dust", right="earlier after dust"), caption="How much earlier the snow was gone after a dusty winter, in hours. The thick bar is the 95 percent confidence interval.",
         checknote="14 of 14 matched", main=("hours_earlier", 48, 48, 14, 14),
         points=[("What was done", "The day without snow was compared between dusty and clean winters on 186 slopes in three mountain ranges."), ("What it does not say", "The data do not tell why. Darker snow takes up more sunlight, but dusty winters may also be warmer.")],
         card=dict(summary="Dust makes snow darker, and dark snow takes up more sunlight. The study asks if the snow is gone earlier after a winter with much dust.", data="The last day with snow on 186 slopes in three mountain ranges, over 40 winters.")),
    dict(id="climate-04", lab="climate", title="Do storms follow the track of the storm before?", short="Storm tracks", stage=10, act="", back={2: 1, 5: 4, 7: 2}, ago=14, cost=81, evidence="weak", open=True,
         answer="Could not be tested. The radar data cover one season, which is too short to tell a pattern from chance.", why="In most regions only one storm was seen in that season. A pattern shows only over several seasons.", main=("share_on_the_same_track", 0.2, None, 6, 5),
         points=[("What was done", "900 radar images of 15 regions in one season were searched for storms on the same track."), ("What would help", "Radar data of at least ten seasons. None are open to use yet.")],
         card=dict(summary="A storm leaves cold water behind, which could steer the next one. The study asks if storms tend to follow the track of the one before.", data="900 radar images of storms in 15 regions in one season.")),
    dict(id="genomics-01", lab="genomics", title="Are genes near the end of a chromosome less active?", short="Genes near the end", stage=10, act="", back={2: 1, 3: 1, 5: 3, 7: 1, 9: 1}, ago=4, cost=112, evidence="moderate",
         answer="Yes. Genes near the end of a chromosome were about half as active as genes in the middle.", why="The gap stayed when genes of the same length and kind were compared. It got smaller, but did not vanish, when the outermost genes were left out.",
         figure=dict(type="ci", lo=0.5, hi=1.3, pt=0.9, min=-2, max=2, ref=0, refLabel="no difference", left="more active", right="less active"), caption="How much less active the genes near the end were, in steps of log2 (1 means half as active). The thick bar is the 95 percent confidence interval.",
         checknote="11 of 11 matched", main=("activity_gap_log2", 0.9, 0.9, 11, 11), charts={"activity.png": "Mean activity by chromosome: genes near the end (solid line) and genes in the middle (dashed line). Invented numbers."},
         points=[("What was done", "300 genes near the end of a chromosome were compared with 300 genes of the same length and kind in the middle."),
                 ("What it means", "A study that compares the activity of genes should also say where on the chromosome they are."),
                 ("What it does not say", "Genes near the end differ in other ways too. The study cannot tell if the place itself makes them less active.")],
         card=dict(summary="The ends of chromosomes are packed more tightly than the rest. The study asks if the genes there are less active, and by how much.",
                   novelty="Older work looks at single chromosomes. All twelve were not compared in one plan.", data="Activity of all genes of a model plant in 40 tissues, and their place on the chromosome.",
                   power="With 300 pairs of genes the study can see a difference of 0.6.", unblocks="The method of pairs of genes can be used again for G02 and G03."),
         about=[("Why it matters", "Many studies compare how active genes are. If the place on the chromosome plays a part, they have to correct for it.")],
         dataset=dict(key="gene-activity", id="Gene activity of a model plant, 40 tissues", version="1.2", licence="CC BY 4.0", unit_column="gene", units=600, mb=18),
         plan=dict(hypotheses=[("H1", "Genes near the end of a chromosome are less active than genes of the same length and kind in the middle.")], null="The labels end and middle are swapped at random within each pair of genes, 10,000 times.",
                   refute="The interval of the difference includes zero, or the difference vanishes when the outermost genes are left out.")),
    dict(id="genomics-02", lab="genomics", title="Do plants with a large genome flower later?", short="Genome and flowering", stage=7, act="number", back={3: 1, 5: 2, 6: 1}, ago=0, cost=58, main=("days_later", 4.2, 2.9, 9, 8),
         card=dict(summary="A large genome takes longer to copy each time a cell divides. The study asks how many days later such plants flower.", novelty="Genome sizes and flowering days are both published. They were not compared within one family before.",
                   data="840 plants of 42 species of the same family, half of them with a large genome.", power="Enough to see a difference of 3 days.", unblocks="Breeders could estimate the flowering day from the genome size."),
         plan=dict(hypotheses=[("H1", "Species with a large genome flower at least 3 days later than species with a small one.")], null="The labels large and small are swapped at random between the species, 5,000 times.", refute="The mean difference is below 3 days.")),
    dict(id="genomics-03", lab="genomics", title="Do active genes change more slowly?", short="Slow active genes", stage=8, act="run", back={3: 1, 5: 1, 7: 1}, ago=0, cost=47, main=("rate_gap", 0.4, 0.4, 10, 10),
         card=dict(summary="An error in a gene that is used all the time does more harm. The study asks if such genes change less between species.", data="The same 100 genes in 25 species of plants, and how active each one is.", unblocks="It completes the picture that began with G01.")),
    dict(id="genomics-04", lab="genomics", title="Does a heat shock change gene activity for three hours?", short="After a heat shock", stage=10, act="", back={2: 2, 5: 2, 6: 1}, ago=11, cost=88, evidence="weak",
         answer="No. Gene activity was changed for about one hour after the shock, not for three.", why="After that hour the heated plants could not be told from the plants without a shock.",
         figure=dict(type="ci", lo=51, hi=73, pt=62, min=0, max=240, ref=180, refLabel="three hours", left="short", right="long"), caption="How long gene activity was changed after the shock, in minutes.", checknote="8 of 9 matched", main=("minutes_changed", 62, 62, 9, 8),
         points=[("What was done", "84 series of measurements after a heat shock were compared with 84 series without one."), ("What it does not say", "All series come from one species. Other plants may need longer.")],
         card=dict(summary="Many experiments wait three hours after a heat shock. The study asks how long the change really lasts.", data="Gene activity in 84 series after a heat shock and 84 series without one.")),
    dict(id="genomics-05", lab="genomics", title="Does a cold shock change gene activity for longer?", short="After a cold shock", stage=3, act="stop", back={2: 1, 3: 1}, ago=20, cost=14, replaced="G04", ended="Only nine open series follow a cold shock. G04 asks a similar question about heat, and 84 series are open.",
         card=dict(summary="The study wanted to know how long genes stay changed after a cold shock.", data="Gene activity in nine series after a cold shock.")),
    dict(id="climate-05", lab="climate", title="Do small lakes warm faster than large ones?", short="Warming lakes", stage=1, act="run", back={0: 1}, ago=0, cost=4,
         card=dict(summary="A small lake holds less water to heat. The study asks if small lakes have warmed faster than large ones.",
                   novelty="Reports give the mean of all lakes. Their size was not used to compare them.", data="Surface temperature of 30 lakes from satellites, over 20 years.",
                   power="With 30 lakes the study can see a difference of 0.2 degrees in ten years.", unblocks="It would show if satellite data are good enough for small lakes.")),
]

def memo(happened, ask, blocks, options, best, reason, nothing):   # the fields of a question, as the factory writes them (factory/core/points.py)
    return dict(happened=happened, question=f"{happened} {ask}", blocks=blocks, options=list(options), effects=options, recommendation=best, reason=reason, if_nothing=nothing)

ASKS = {   # the open questions: study -> hours it has waited, and the question. {run} is the run it is about.
    "climate-01": (5, dict(action="revise_limit:5-analysis", short="Six reviews asked for changes at the analysis", default="stop the project", **memo(
        "AI reviewers asked for changes to the analysis six times in a row, so the study stopped to ask you. A second agent calculates every number again to find errors.", "Give C01 six more rounds, or stop it?", "All work on C01.",
        {"allow 6 more rounds": "The agents go on with the analysis. A round has cost about $5 so far. After six more objections you are asked again.", "stop the project": "The study ends here without a result. All records stay."},
        "allow 6 more rounds", "The number of serious objections fell from five to one, so the rounds do improve the work.", "The study waits. It costs nothing, and nothing is lost."))),
    "genomics-02": (31, dict(action="carried_primary:{run}", short="The main number did not match", default="stop the project", **memo(
        "The main number of the study is not certain. The analysis says that plants with a large genome flower 4.2 days later, a second calculation by another agent says 2.9.", "Go on with G02 without this number, or stop it?", "The last steps of G02: the check, the report and its review.",
        {"carry it as a tag": "The study goes on. Its report says that this number was not confirmed, and no claim may use it. The steps that are left cost about $27 in G01.", "stop the project": "The study ends here without a report. All records stay."},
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
UNKNOWN = {("genomics-01", 8), ("climate-01", 6), ("web-02", 4)}   # tries whose cost the ledger never learned, because the computer was restarted: project and step

# The software labs, with a ledger of their own as in a real factory. packs: work packages as (what, tests, tests that pass).
# tests None: the package is not built yet. pass None: it is built, but the check of all tests has not run yet.
# A software lab works on one project at a time (MAX_ACTIVE_PER_LAB in factory/packs/software/pack.py). So each lab here has one open project, and the
# others came before it, one after the other: `ago` leaves room for each. cp/test/demo.test.ts checks this.
SOFT = [("web", "Web Apps Lab", "Builds small web apps for research groups."), ("dev", "Developer Tools Lab", "Builds small tools for programmers."), ("sec", "Security Lab", "Builds small parts that keep data safe.")]
PROGRAMS = [
    dict(id="web-01", lab="web", title="A sample tracker for a laboratory", short="Sample tracker", stage=6, act="", back={1: 1, 2: 1, 3: 3, 4: 1}, ago=13, cost=138,
         card=dict(summary="A laboratory enters each sample that arrives, and the app says where it is and what was done with it.", users="People who work in a laboratory.",
                   done_when="It gives the right place and history for each of twelve test deliveries."),
         packs=[("Store samples and their places", 14, 14), ("Follow each step of a sample", 31, 31), ("The sample page and its label", 22, 22)],
         answer="Released. It gives the right place and history for all twelve test deliveries.", why="All 67 tests pass, and each of the 18 requirements has at least one.",
         points=[("What it does", "It stores samples and their places, keeps each step with its date, and prints a label."), ("What it does not do", "It does not read the values of a machine. Somebody has to type them in.")]),
    dict(id="web-02", lab="web", title="A booking page for a microscope", short="Microscope booking", stage=3, act="ask", back={0: 1, 2: 2}, ago=0, cost=81,
         card=dict(summary="Researchers see which hours of the microscope are free and book one. Today they use a paper list on the door.", users="Researchers who share a microscope.", done_when="A researcher books an hour in under a minute, and no hour is ever booked twice."),
         packs=[("The microscope and its hours", 18, 18), ("Make and cancel a booking", 26, 24), ("The page with the free hours", 21, 21)]),
    dict(id="web-03", lab="web", title="A service that checks if a data file is complete", short="Data file check", stage=6, act="", back={0: 1, 3: 1}, ago=5, cost=94,
         card=dict(summary="Other programs send a table to this service and learn which values are missing or impossible. The service stores nothing.", users="Other programs of a research group.", done_when="It gives the right answer for 200 test files and keeps none of them."),
         packs=[("Check a table", 24, 24), ("The address that other programs call", 17, 17)],
         answer="Released. It gives the right answer for all 200 test files.", why="All 41 tests pass, and each of the 12 requirements has at least one. No test file was left on the disk.",
         points=[("What it does", "It names each missing or impossible value and its row."), ("What it does not do", "It does not know if a possible value is true.")]),
    dict(id="web-04", lab="web", title="A stock list for lab chemicals", short="Chemical stock list", stage=1, act="stop", back={0: 1, 1: 2}, ago=10, cost=21,
         ended="The ordering system of the institute already counts what is used. This list would need the same numbers typed in a second time, and two designs found no way around that.",
         card=dict(summary="A list of all chemicals in the store. It says what has to be ordered before it runs out.", users="People who look after the store of a laboratory.", done_when="It names the right chemicals for each of eight sample weeks.")),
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
    dict(id="sec-01", lab="sec", title="A crypto module for measuring devices", short="Crypto module", stage=1, act="talk", back={1: 1}, ago=0, cost=18,
         card=dict(summary="Small devices in the field send their readings to a server. This module encrypts them on the way, so that nobody can read or change them.", users="Programmers of small measuring devices.", done_when="All 40 sample messages arrive unchanged, and each message that was changed on the way is refused.")),
]
# The talks of that project with an expert, both invented. The first is over and gave cards. The second is a request that waits for the owner.
# hours: how long ago it was asked, approved, begun and confirmed. A use is: stage, status, where, why.
_REQ, _DES = "0-requirements", "1-design"
TALKS = [
    dict(hours=(24, 23, 22.5, 21.8), role="TLS engineer", minutes=30, cost=1.9, sources=[], field="TLS",
         why="The brief asks for a safe connection, but it does not say which versions and checks count as safe.", cost_if_wrong="The devices are in the field for ten years. A wrong choice means a visit to each of them.", hold_stage=_REQ,
         topics=[dict(question="Which versions of TLS should the module offer?", decides="Which requirements the module has for its connection.", done_when="A lowest version is named, with a reason.", assumption="Version 1.2 and later.", options=["only 1.3", "1.2 and later"], looked=[dict(where="RFC 9325", found="It allows version 1.2 under conditions and prefers 1.3."), dict(where="The brief", found="It asks for a safe connection and names no version.")]),
                 dict(question="May a device connect when it cannot check the certificate?", decides="What the module does with a wrong clock or an unknown sender.", done_when="It is clear what happens in both cases.", assumption="No connection without a full check.", options=[], looked=[dict(where="The brief", found="It does not mention certificates."), dict(where="Manual of the device", found="The clock can be wrong after a long time without power.")])],
         cards=[(dict(topic="T1", type="decision", strength="must", statement="Offer TLS 1.3 only.", reason="Both ends are new, so nothing old has to be supported.", holds_for="Devices and servers that this project builds.", not_for="A server of another company.", otherwise_when="A customer has to keep an old server.", basis="experience", quotes=["You own both ends. Then there is no reason to carry 1.2 around."], referral=""),
                 [(_REQ, "follows", "Requirement 3: version 1.3 only", ""), (_DES, "follows", "Design, part 2: the settings of the connection", "")]),
                (dict(topic="T2", type="warning", strength="must", statement="Never switch the certificate check off, not even for a test build.", reason="Test settings end up in the product.", holds_for="All builds.", not_for="", otherwise_when="", basis="experience", quotes=["I have seen a test switch go out to customers twice."], referral=""),
                 [(_REQ, "follows", "Requirement 5: no switch for the check", ""), (_DES, "follows", "Design, part 2: the check has no setting", "")]),
                (dict(topic="T2", type="decision", strength="should", statement="Get the time from the server before the first check of a certificate.", reason="A new device often starts with a wrong clock.", holds_for="Devices without a battery for their clock.", not_for="", otherwise_when="", basis="practice", quotes=["Half of the odd failures are just a clock from 1970."], referral=""),
                 [(_REQ, "not here", "", "The requirements do not say how a device gets its time."), (_DES, "departs", "", "The device in this project has a clock with its own battery. The design refuses the connection when the clock is clearly wrong.")]),
                (dict(topic="T2", type="open", strength="note", statement="It is not clear how a device gets a new certificate after ten years.", reason="", holds_for="", not_for="", otherwise_when="", basis="", quotes=["I do not know. Ask somebody who runs devices in the field."], referral="Somebody who runs devices in the field"), [])]),
    dict(hours=(3,), sources=["docs/requirements.sdoc", "docs/design.md"], field="key storage in small devices",
         why="The design has to say where the secret key of a device lies. The team found two ways and cannot tell which one holds against a person who opens the device.", cost_if_wrong="Whoever reads one key can send false readings in the name of that device. The place of the key cannot be changed later.", hold_stage=_DES,
         topics=[dict(question="Is the protected memory of the main chip enough for the key, or does the device need a chip of its own for it?", decides="The parts of the device and how the module reaches the key.", done_when="One way is named, and when the other one would be right.", assumption="The protected memory of the main chip is enough.", options=["memory of the main chip", "a chip for the key"],
                      looked=[dict(where="Manual of the main chip", found="The memory can be locked, but the manual says nothing about a person who opens the chip."), dict(where="Two published attacks", found="Both need the device in hand and equipment of a laboratory.")]),
                 dict(question="What should a device do when its key was read by somebody?", decides="If the server can lock out one device.", done_when="It is clear who does what.", assumption="The server keeps a list of devices that it refuses.", options=[], looked=[dict(where="The requirements", found="They ask for a way to replace a key and do not say how."), dict(where="The brief", found="It says nothing about a stolen device.")])]),
]
SOFT_OBJECTIONS = {
    0: ["Two requirements say the opposite about an empty list."], 1: ["Two parts of the program both write the same list. One of them must own it.", "The design needs numbers that nobody has. It does not say who types them in."],
    2: ["No test covers an empty input.", "One test can never fail, whatever the program does."],
    3: ["The program stops at a wrong input. The requirement asks for a message.", "The same rule is written in two places, and the two can come to differ.", "The page loads a font from another server. A requirement forbids that."],
    4: ["One requirement was checked by reading only. It asks for a test."], 5: ["The start command is missing in the instructions."],
}
# A question of the software team. Its text, options and recommendation are the ones that stuck_point() in factory/packs/software/pack.py
# writes: that team does not explain its choices, so the demo does not either. Only the two failing tests are invented.
FAILURES = [("REQ-014 two researchers book the same hour in the same second: only one booking is kept", "expected 1 booking, found 2"),
            ("REQ-015 the second researcher is told that the hour is taken", "expected the text \"This hour is taken\", found \"Booked\"")]
MORE = "one more fix round with this evidence"
# A question of an author that rated its own risk too low: the program raises it from 1 to 3 (CLASS_FLOOR in factory/core/hips.py)
SOFT_LOW = {"type": "decision", "class": "security", "importance": 1, "action": "hip", "raised_by": "designer", "blocking": False, "blocks": [],
    "short": "Who may see the names in the list of bookings?",
    "question": "The brief does not say who may see which researcher has booked an hour. The design shows the names only after signing in.",
    "evidence": [{"locator": "docs/requirements.sdoc", "note": "No requirement says who may read the names."}],
    "options": ["only people who are signed in", "everybody"], "do_nothing_option": "only people who are signed in",
    "recommendation": "only people who are signed in", "default": "only people who are signed in", "assumed": "only people who are signed in"}
SOFT_ASK = ("web-02", 3, {"class": "plan", "importance": 3, "action": "stuck", "stage": "3-build", "failures": [n for n, _ in FAILURES],
    "short": "A booking page for a microscope: 2 failure(s) survived 2 fix rounds at 3-build",
    "question": "These failures are the same in the last 3 checks of 3-build. Which stage owns them: one more fix round (the implementer gets this evidence), "
                "the tests (a test is wrong, flaky or not feasible), or the design (the design cannot meet it)?",
    "evidence": [{"locator": "ledger records green_check/focus_check at 3-build (newest 3)", "note": "\n".join(f"{n}: {m}" for n, m in FAILURES)}],
    "options": [MORE, "reopen the tests stage", "reopen the design stage", "stop the project"], "do_nothing_option": "stop the project",
    "recommendation": MORE, "default": "stop the project", "blocks": ["3-build"]})

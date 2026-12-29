"""The two projects of the demo that several teams work on. Everything here is invented, like in studies.py: no tool, page or price below is real.

First comes Discovery, then the owner decides, then Software. `notes` is at its second team, `cites` waits for the owner between the two.
A project: id, title, short, limit (dollars), goal, days (its first run was that many days ago), found (what each search says), cost of the
discovery, brief (the main text that is handed over) and the answer of the owner, if there is one.
"""
SEARCHES = [("search_tools", "found_tools", "T"), ("search_literature", "found_literature", "L"), ("search_users", "found_users", "U")]
PROJECTS = [
    dict(id="notes", title="Lab notebook search", short="Lab notebook search", limit=150, days=6, hours=100, cost=13.6,
         goal="""We are a group of four and keep our lab notebooks as text files, one folder for each person. When somebody asks what was done with a sample, we open file after file.

I want a small tool. I type a sample number or a word, and it shows every entry about it, in order of time.

## Questions

- Is there a free tool that does this without sending our notes to a server?
- Do other groups want this, or only we?
""",
         recommends="build", claim="Each tool that was found sends the notes to a server or does not know sample numbers.",
         sources=[("T1", "An online lab notebook", "example.org/notebook", "Your notes are stored on our servers.", True), ("T2", "A search for text files", "example.org/search", "Finds each line that holds the word.", True),
                  ("L1", "A survey of how groups keep notes", "example.org/survey", "Most groups keep at least a part of their notes in files.", True), ("U1", "A forum of laboratory staff", "example.org/forum", "I repeated a test because I could not find the old entry.", True)],
         brief="""# Lab notebook search

*Demo text. The tools, pages and people in it are invented.*

## Recommendation

build. Each tool that was found sends the notes to a server or does not know sample numbers [T1] [T2].

## The problem

A group keeps its notes in many files. Entries are not found again, and tests are done twice [U1].

## Who has it

Research groups that keep their notes as files. A survey says that most groups do so for at least a part of them [L1]. It does not say how many would use a tool.

## What exists already

| Tool | What it does | What is missing |
|---|---|---|
| Online notebook [T1] | stores and finds notes | works only on a server of the maker |
| Text search [T2] | finds each line with a word | does not know that S-12 and S012 are the same sample |

## Smallest useful version

1. Read all notebooks of a folder.
2. Know the sample numbers, however they are written.
3. Show every entry about one sample, in order of time.
4. Open the entry in its file.

No account, no server and no change to the notes.

## What would prove it useful

The group uses it for four weeks and finds nine of ten old entries in under a minute.

## Risks and cost

Each person writes sample numbers in another way. If the tool misses some, nobody will trust it. Building it costs about 80 to 120 dollars. This is a guess.

## What is not known

Whether larger groups would use it. No source says so.
""",
         answer=("build", "Only on our own computers. It must never change a note.", 92)),
    dict(id="cites", title="A citation checker", short="Citation checker", limit=100, days=1, hours=5, cost=9.4,
         goal="""Our last paper had twelve wrong references: a wrong year, a dead link, a paper that was withdrawn. A reviewer found them, not we.

I want a tool that checks the reference list of a paper before we send it in.

## Questions

- Does a free tool do this already?
- How do other groups solve it?
""",
         recommends="use an existing tool", claim="A free checker finds all twelve kinds of error that the last paper had.",
         sources=[("T1", "A checker for reference lists", "example.org/checker", "Compares each entry with the public registers.", True), ("T2", "A reference manager", "example.org/manager", "Marks papers that were withdrawn.", True),
                  ("L1", "A study of errors in references", "example.org/errors", "About one reference in ten has an error.", False), ("U1", "A forum of authors", "example.org/authors", "We run the checker the day before we send the paper.", True)],
         brief="""# A citation checker

*Demo text. The tools, pages and people in it are invented.*

## Recommendation

use an existing tool. A free checker finds all twelve kinds of error that the last paper had [T1].

## The problem

Reference lists hold wrong years, dead links and papers that were withdrawn. Twelve were found in the last paper.

## Who has it

Everybody who writes papers. In a forum, authors say that they run a checker the day before they send a paper [U1].

## What exists already

| Tool | What it does | What is missing |
|---|---|---|
| Reference checker [T1] | compares each entry with the public registers | does not read what the paper says |
| Reference manager [T2] | marks papers that were withdrawn | does not find a wrong year |

## Smallest useful version

If you still build it: a command that reads a reference list and names each entry that no register knows.

## What would prove it useful

The next three papers come back without a remark about a reference.

## Risks and cost

A checker cannot tell if a paper supports the sentence that cites it. The free tool costs nothing. Building one costs about 60 dollars. This is a guess.

## What is not known

How many errors the free checker misses. A study says that about one reference in ten has an error [L1].
""",
         answer=None),
]

# the job of the Software team in `notes`, in the form of PROGRAMS in studies.py
PROGRAM = dict(id="notess2-s01", lab="notess2", code="NOTE-2", kind="project", title="Lab notebook search", short="Lab notebook search", stage=2, act="run", back={0: 1}, ago=0, cost=34,
               card=dict(summary="The tool reads all notebooks of a group, knows the sample numbers and shows every entry about one sample in order of time.", users="A research group of four, on its own computers.", done_when="It finds every entry for each of ten sample numbers."),
               packs=[("Read the notebooks", None, None), ("Know the sample numbers", None, None), ("The page with the entries", None, None)])

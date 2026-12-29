"""The two projects of the demo that several teams work on. Everything here is invented, like in studies.py: no tool, page or price below is real.

First comes Discovery, then the owner decides, then Software. `meals` is at its second team, `plants` waits for the owner between the two.
A project: id, title, short, limit (dollars), goal, days (its first run was that many days ago), found (what each search says), cost of the
discovery, brief (the main text that is handed over) and the answer of the owner, if there is one.
"""
SEARCHES = [("search_tools", "found_tools", "T"), ("search_literature", "found_literature", "L"), ("search_users", "found_users", "U")]
PROJECTS = [
    dict(id="meals", title="A weekly shopping list", short="Shopping list", limit=150, days=6, hours=100, cost=13.6,
         goal="""We are a family of four and plan our meals on Sunday. Then somebody writes the shopping list by hand and forgets something each time.

I want a small tool. I choose the meals of the week, and it writes one shopping list, with the same goods added up.

## Questions

- Is there a free tool that does this without an account?
- Do other families want this, or only we?
""",
         recommends="build", claim="Each tool that was found needs an account or adds up only its own recipes.",
         sources=[("T1", "Meal planner with an account", "example.org/planner", "Create your account to save a list.", True), ("T2", "Recipe box with a list", "example.org/recipes", "The list covers the recipes from our collection.", True),
                  ("L1", "A survey of how households shop", "example.org/survey", "Most households write the list by hand.", True), ("U1", "A forum about family meals", "example.org/forum", "I buy milk twice because it stands on the list twice.", True)],
         brief="""# A weekly shopping list

*Demo text. The tools, pages and people in it are invented.*

## Recommendation

build. Each tool that was found needs an account or adds up only its own recipes [T1] [T2].

## The problem

A family plans its meals and writes the shopping list by hand. Goods are forgotten, or they are bought twice because two meals need them [U1].

## Who has it

People who plan the meals of a week for more than one person. A survey says that most households write the list by hand [L1]. It does not say how many would use a tool.

## What exists already

| Tool | What it does | What is missing |
|---|---|---|
| Meal planner [T1] | plans a week and writes a list | works only with an account |
| Recipe box [T2] | adds up the goods of its recipes | takes no meals of your own |

## Smallest useful version

1. Write down a meal once, with its goods and amounts.
2. Choose the meals of a week.
3. Get one list in which the same goods are added up.
4. Print the list, or open it on a phone at home.

No account, no prices and no shops.

## What would prove it useful

The family uses it for four weeks and does not go back to paper.

## Risks and cost

Typing in the first twenty meals takes an evening. If nobody does it, the tool stays empty. Building it costs about 80 to 120 dollars. This is a guess.

## What is not known

Whether people who live alone would use it. No source says so.
""",
         answer=("build", "Only for our home network. No prices.", 92)),
    dict(id="plants", title="A plant water reminder", short="Plant reminder", limit=100, days=1, hours=5, cost=9.4,
         goal="""Twelve plants stand in our office, and each one needs water at another time. Two have died this year.

I want a page that says each morning which plants need water today.

## Questions

- Does a free tool do this already?
- How do other offices solve it?
""",
         recommends="use an existing tool", claim="A shared calendar with repeated entries covers all twelve plants.",
         sources=[("T1", "A calendar with repeated entries", "example.org/calendar", "Repeat an entry every 3, 7 or 14 days.", True), ("T2", "A plant app for the phone", "example.org/plants", "Up to five plants are free.", True),
                  ("L1", "A guide to house plants", "example.org/guide", "Check the soil. A fixed rhythm is only a start.", False), ("U1", "A forum of office workers", "example.org/office", "One person looks after all plants, and it works.", True)],
         brief="""# A plant water reminder

*Demo text. The tools, pages and people in it are invented.*

## Recommendation

use an existing tool. A shared calendar with repeated entries covers all twelve plants [T1].

## The problem

Twelve plants need water on different days, and nobody feels responsible. Two have died.

## Who has it

Offices with many plants and no fixed person for them. In a forum, people say that one person who looks after all plants solves it [U1].

## What exists already

| Tool | What it does | What is missing |
|---|---|---|
| Shared calendar [T1] | repeats an entry every 3, 7 or 14 days for everybody | does not know who has watered |
| Plant app [T2] | reminds one person | only five plants are free |

## Smallest useful version

If you still build it: a page with the twelve plants, the plants of today on top, and a button that says who has watered.

## What would prove it useful

No plant dies in six months.

## Risks and cost

A page that nobody opens helps no plant. The calendar costs nothing. Building the page costs about 60 dollars. This is a guess.

## What is not known

How often each of the twelve plants needs water. A guide says that a fixed rhythm is only a start [L1].
""",
         answer=None),
]

# the job of the Software team in `meals`, in the form of PROGRAMS in studies.py
PROGRAM = dict(id="mealss2-s01", lab="mealss2", code="MEAL-2", kind="project", title="A weekly shopping list", short="Shopping list", stage=2, act="run", back={0: 1}, ago=0, cost=34,
               card=dict(summary="The family stores its meals, chooses the ones of a week and gets one list in which the same goods are added up.", users="A family of four, in its home network.", done_when="It makes the right list for each of ten sample weeks."),
               packs=[("Store meals and their goods", None, None), ("Add up the goods of a week", None, None), ("The page and the printed list", None, None)])

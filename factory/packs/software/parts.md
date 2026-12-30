## How this project works

The product has parts: requirements, offers, the check plan, tests and packages. An error in a finished part does not send the project
back. It opens a repair of exactly that part, and all else goes on. `your_job` names the parts you work on.

- **An offer** is what a package gives to the others. The designer writes it into `docs/offers/WP-nn.md`, one page for each package: names,
  parameters, results, errors and an example. The page holds all that a user of the package may rely on, and nothing about its inside.
  `docs/design.md` is the overview. Only packages that name each other in `depends` may use each other, and never in a circle.
- **Authors** change only the parts in `your_job`. The others are locked. If a part is right as it is, leave it and say so in `handoff`:
  a reviewer decides. In a repair that needs a change of one more part, return `more` with the part and the reason, and stop.
- **`what_to_repair`** holds the error with its evidence. **`why_it_failed`** holds what went wrong in earlier tries. Answer each point.
- **Everybody:** when you find an error in a part that is not yours, put it into `reports` with the part, the error, evidence and
  its `severity`. `blocker` or `major`: the product would be wrong, or the next step could not build or test it. Everything else is
  `minor` or `info`: a wording, a missing reference, a case that the next author can decide. Small errors are never repaired on their own.
  They go on as notes. Never work around a blocking one. Others decide about it. This takes the place of `design_conflicts` and of a question with `routes`.
- **Tests:** the tests of one file verify one work package or whole requirements, never two packages.
- **Reviewers and adjudicator:** each finding names its `part`. With `changed_since_the_last_review`, judge the differences and what follows
  from them, also where only something changed that the part depends on. With `first_review`, review the parts in full. In a changed or
  removed test, ask whether as much is verified as before.
- **Programmers:** the program runs your own tests and those of the finished packages that use your offer. Other tests may fail for now.
- `carried_conditions` are small findings and notes of earlier work. Follow those that touch your part, and decide in your own work what they
  leave open. They are never an error that you report again.

# Metro map

Each project is one line. It starts at the left and stops at the station of the stage where the project is now. Labs with the same stages
share one line of station names. The name plate at the left says whose lines these are.

**What it answers:** at which stage did reviewers send the work back, and how often. No other view shows this.

**Reading it.** A loop on the line is one time sent back at the next station. Where the loops have no place, one ring holds their number. The
line of a project that waits for you has the signal colour and ends at a solid block. A dashed line belongs to a project at work, an open
circle to an idle one, a bar to a finished one, and a hatched box to one that ended early. Small points are the stages still to come.

**How it grows.** `plan.ts` first tries lines with the topic beside them, then lines with the code alone. When there are too many lines for
the height, `lean` draws one line for each lab. The projects then stand below their station, and a ring counts how often work was sent
back there, for all projects of the lab together. The first line of the legend says which of the two it is.

**On a phone** each project has its words and below them its line. The name of the present stage stands in the words, not at the station.

**No doors.** The name plates stand between the questions and the lines, so a line from a question would run through them.

**Weak:** with one line for each lab, the history of a single project is lost.

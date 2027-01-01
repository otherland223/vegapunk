# Metro map

Each project is one line. It starts at the left and stops at the station of the stage where the project is now. Labs with the same stages
share one line of station names. The name plate at the left says whose lines these are.

**What it answers:** at which stage did reviewers send the work back, and how often. No other view shows this.

**Reading it.** One ring on a station is one time sent back there, two rings are two, and from three on a ring holds the number. The rings are the
strongest mark, and the lines step back behind them. At the station where the project stands now its own sign has the place, so the rings stand
behind it. Below the names of the stations stands the sum for all projects of these labs, the finished ones too, and the largest sum is bold.

The line of a project that waits for you has the signal colour and ends at a solid block. A dashed line belongs to a project at work, an open
square to an idle one, a bar to a finished one, and a hatched box to one that ended early. Small points are the stages still to come. No circle
but a ring means sent back.

**How it grows.** `plan.ts` first tries a line for each project with topic, state and cost. When these rows would be lower than 22, all finished and
ended projects of a lab share one grey line, with their codes in front of it, and state and cost go. What ended early has its hatched plate there but no box on the line, because the line goes on to the end. The pointer on the plate says the stage where it ended. So each open project keeps its line and
its topic. Only when that is too much, `lean` draws one line for each lab: the projects stand below their station, and a ring counts for all of them.

**On a phone** each project has its words and below them its line. The name of the present stage stands in the words, not at the station.

**No doors.** The name plates stand between the questions and the lines, so a line from a question would run through them.

**Weak:** on a shared line nobody sees which of the finished projects came back. With one line for each lab the history of a single project is lost.

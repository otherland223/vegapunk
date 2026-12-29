# One script on a rented GPU

Some experiments need a graphics card (GPU) that your computer does not have. The research team can run **one script on one machine that is rented for this one job**. You approve each rental. It is off until you set it up, and the factory works the same without it.

> **State on 2026-12-29:** the code is complete, but it has **never rented a real machine**. It was tested with a stand-in for the provider on one computer. Watch the [first real job](#the-first-real-job) yourself.

## What happens

1. You ask for a job in your own terminal: `factory gpu request <project> <script> --reason "..." [--data <id>] [--time-limit <minutes>]`. The script is a committed file of the project. An agent and a Claude session are refused.
2. You get a question that shows the machine, the highest price, the time limit, the data with its licence, the number and size of the files that go out, and the checksum of the script. It makes no recommendation, because the program cannot see whether a table or the script tells something about a person or holds a password. **Check that yourself.**
3. You answer "rent it for this one job", on the web page or in your own terminal.
4. The factory creates the machine, sends the approved files, runs the script, fetches what it wrote, and deletes the machine.
5. The files are in the result store, with a `gpu_result` record in the ledger. What the script printed is in `remote/<question number>.log` in the state folder. It is not in the ledger, because it could reach the prompt of an agent, and the machine could print anything.

One approval pays for one machine. A failed job is never repeated by itself: you get a note, the project goes on, and you ask again if you want.

The script reads `/data/<data set id>/` and writes to `/out/`, as in the local sandbox. Two things are different: it uses the Python packages of the machine, not the locked ones, and it has internet access.

**A report cannot cite the numbers of a rented run yet,** because `factory reproduce` could not calculate them again on your computer.

## Set it up once

The provider is [Runpod](https://www.runpod.io/pricing). It was chosen because a machine can delete itself when its program ends, a prepaid balance is a hard limit, and the job needs only web requests, so the factory gets no new dependency.

1. Make an account at Runpod and **prepay a small amount**, for example 10 USD. Leave **auto-pay off**. This is your hard limit: at a balance of 0, Runpod ends every machine without a network volume, and the factory uses none ([billing](https://docs.runpod.io/accounts-billing/billing)). The limit of 80 USD per hour that an account has by default is far too high to protect you.
2. Make an API key with the permission "Restricted" and these rights only: `pods:read`, `pods:write`, `catalog:read`.
3. Put the key, alone on one line, into `~/.config/factory/runpod.key` and run `chmod 600` on it. Agents cannot read this folder.
4. Write `~/.config/factory/gpu.json`:

```json
{"provider": "runpod", "gpu": "NVIDIA A40", "region": "EUROPE", "usd_per_hour": 1.0, "max_usd": 5, "max_minutes": 180}
```

| Setting | Meaning | Without it |
|---|---|---|
| `provider` | `runpod`, or `fake`: the job runs in the local sandbox and costs nothing. Good for a first try | needed |
| `gpu` | One card, with the name from [Runpod's list](https://docs.runpod.io/references/gpu-types). An A40 with 48 GB cost 0.59 USD per hour in December 2026 | `NVIDIA A40` |
| `region` | Where the machine may stand. `EUROPE` is the continent, not only the EU | `EUROPE` |
| `data_centers` | Only these data centres, for example `["EU-RO-1"]` | all of the region |
| `usd_per_hour` | A machine that costs more is deleted before anything is sent | 1.0 |
| `max_usd`, `max_minutes` | A job above this cannot be asked for | 5.0 and 180 |
| `image` | The container image with Python and the packages | a PyTorch image of Runpod |

`factory gpu status` shows the settings and every rental. To switch it off, delete `gpu.json` when no machine is open.

## Limits that protect you

**Money and time**

- The highest price in the question is the price per hour times the time limit, plus five minutes. It follows from Runpod's documentation and is not a promise of Runpod. The time counts from the creation of the machine.
- The cost in the ledger is the price per hour times the time until the delete, not the provider's bill. When the price or the end is not known, it is an upper estimate and says so.
- The machine ends at the time limit by itself, also when your computer is off. Three minutes later comes a second limit that Runpod keeps. That one [stops the machine and does not delete it](https://docs.runpod.io/pods/pod-lifecycle): the card is no longer paid, but the machine stays in your list until the factory or you delete it.
- When the job dies on your side, the factory deletes the machine the next time a worker or the supervisor runs. `factory gpu clean` does it at once. If a machine cannot be deleted, you get a note with the page where you do it by hand, and the factory keeps trying.
- An approval that was used stays used, also after a restore of a backup.

**Data**

- Only the script and the open part of the data that you name go out. Refused are: held-back data, every licence other than CC0, CC BY 4.0 and Apache 2.0, data that does not come from a public data host, raw recordings of single persons, and every confirmatory project.
- The key and the ledger stay on your computer. The script runs without administrator rights on the machine.
- An answer that a Claude session passes on for you is refused. This guards against mistakes: the check reads a variable that Claude Code sets, and a program that runs as your user can remove it.

## The first real job

Never tried: a request to the real Runpod, a real GPU, the real image, and an upload through Runpod's web proxy. Start with a script that only prints the name of the card, with a limit of 10 minutes. It shows whether

- the image starts, and its Python can run the program,
- the user `nobody` may use the graphics card,
- the proxy takes parts of 16 MB,
- Runpod names the price and the data centre as its pages say (without them the machine is deleted before anything is sent),
- the machine is gone from the Runpod page after the job, and also after you switch your computer off in the middle of one.

What was tested is in `tests/test_remote.py`: the whole way with the provider `fake`, and the Runpod code against a small local server that answers as Runpod's documentation describes.

**Not built:** several machines at once, agents that ask for a rental themselves, other tasks on a remote machine, going on with a job that was stopped, and the way from a result file into a report.

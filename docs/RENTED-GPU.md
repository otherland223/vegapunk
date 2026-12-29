# One script on a rented GPU

Some experiments need a graphics card (GPU) that your computer does not have. The research team can run **one script on one machine that is rented for this one job**. You approve each rental. It is off until you set it up, and the factory works the same without it.

> **State on 2026-12-29:** the code is complete, but it has **never rented a real machine**. It was tested with a stand-in for the provider on one computer. [What was tested](#what-was-tested-and-what-never-ran) has the list. Watch the first real job yourself.

## What happens

1. You ask for a job: `factory gpu request <project> <script> --reason "..." [--data <id>] [--time-limit <minutes>]`. The script is a committed file of the project. Ask in your own terminal: an agent of the factory and a Claude session are refused.
2. The factory asks you back with a HIP (a question that waits for your decision). It shows the machine, the highest price, the time limit, the data sets with their licence, the number and size of the files that go out, the machine's image and the checksum of the script. The ledger keeps the checksum of each file.
3. You answer "rent it for this one job", on the web page or in your own terminal. An answer that a Claude session passes on for you is refused. One task copies the approved files to a private folder, compares the copies with the approved checksums, creates the machine, sends the copies, runs the script, fetches what the script wrote, compares the checksums and deletes the machine.
4. The result is a folder of files in the result store and a `gpu_result` record in the ledger. The cost stands in the run, next to the costs of the agents. It is the price per hour times the time until the delete, not the provider's bill. When the price or the end of the machine is not known, it is an upper estimate from the approved price, and the note or the record says so.
5. What the script printed is in `remote/<question number>.log` in the state folder, and the names of the result files with their checksums are in `remote/<question number>.files`. The ledger holds only the exit code and the paths, because its texts can reach the prompt of an agent, and the machine could print anything.

One approval pays for one machine. A failed job is never repeated by itself: you get a note, the project goes on, and you ask again if you want.

The script reads `/data/<data set id>/` and writes to `/out/`, as in the local sandbox. `JOB_ROOT` is `/` on the machine. Two things are different there: it uses the Python packages of the machine's image, not the locked ones, and it has internet access.

## Set it up once

The provider is [Runpod](#why-runpod). You do these steps, not the factory:

1. Make an account at Runpod and **prepay a small amount**, for example 10 USD. Leave **auto-pay off**. This is your hard limit: at a balance of 0, Runpod ends every machine without a network volume, and the factory uses none ([billing](https://docs.runpod.io/accounts-billing/billing)). The limit of 80 USD per hour that an account has by default is far too high to protect you.
2. Make an API key with the permission "Restricted". It needs to read and write Pods and to read the catalog (`pods:read`, `pods:write`, `catalog:read`), nothing else.
3. Put the key into `~/.config/factory/runpod.key` and run `chmod 600` on it. Agents cannot read this folder.
4. Write `~/.config/factory/gpu.json`:

```json
{"provider": "runpod", "gpu": "NVIDIA A40", "region": "EUROPE", "usd_per_hour": 1.0, "max_usd": 5, "max_minutes": 180}
```

| Setting | Meaning | Without it |
|---|---|---|
| `provider` | `runpod`, or `fake`: the job runs in the local sandbox and costs nothing. Good for a first try | needed |
| `gpu` | One card, with the name from [Runpod's list](https://docs.runpod.io/references/gpu-types) | `NVIDIA A40` |
| `region` | Where the machine may stand. `EUROPE` is the continent, not only the EU | `EUROPE` |
| `data_centers` | Only these data centres, for example `["EU-RO-1"]` | all of the region |
| `usd_per_hour` | A machine that costs more is deleted before anything is sent | 1.0 |
| `max_usd`, `max_minutes` | A job above this cannot be asked for | 5.0 and 180 |
| `image` | The container image with Python and the packages | a PyTorch image of Runpod |

To switch it off, delete `gpu.json` when `factory gpu status` shows no open machine. `factory gpu status` shows the settings and every rental.

## Limits that protect you

- **Price.** The highest price in the question is the price per hour times the time limit, plus five minutes for the provider's own stop. It is an upper limit from Runpod's documented behaviour, not a promise of Runpod.
- **Time.** The time counts from the creation of the machine, so loading the image is part of it.
- **The machine ends by itself.** Its main program stops at the time limit, also when your computer is off. Runpod then deletes the machine (`terminateOnExit`). Three minutes later comes a second limit that Runpod keeps itself (`stopAt`). By Runpod's page `stopAt` [stops the machine and does not delete it](https://docs.runpod.io/pods/pod-lifecycle): the graphics card is no longer paid and the disk of the container is wiped, but the machine stays in your list until the factory or you delete it.
- **The cleaner.** When the job's process dies, the factory deletes the machine and writes down its cost the next time a worker starts (`factory work`, the pilot) or `factory supervise` or `factory reap` runs. If nothing starts, the machine ends at its time limit. `factory gpu clean` does it at once, and also finds machines of this factory that no local file names.
- **A machine that cannot be deleted.** You get a note that names the machine and the page where you delete it by hand. It also stands in the digest under "Needs the owner". The factory tries again in every pass.
- **A stop at the last moment.** When the factory is stopped after a job is done and before its result is in the ledger, the result is kept and written when the factory goes on. No second machine is rented.
- **A restore.** A backup holds the list of used approvals, and a restore only adds to the list that is there. An approval that was used stays used.
- **What goes out.** Only the script and the exploration part of the data sets that you name. Refused are: held back data, every licence other than CC0, CC BY 4.0 and Apache 2.0, data that does not come from a public data host, raw recordings of single persons, and every confirmatory project (a study whose plan you signed before the data was opened).
- **What you must check yourself.** The program cannot see whether a table or the script tells something about a person or holds a password. That is why it recommends nothing in the question.
- **Who approves.** The check for a Claude session reads a variable that Claude Code sets. It guards against mistakes. A program that runs as your user and removes the variable gets past it.
- **The key** stays on your computer. The key file must hold the key alone on one line, and no error text shows the key. The machine gets the checksum of a password that is made new for each job. The script runs without administrator rights there and does not see the variables of the provider.
- **The ledger** stays on your computer. The machine never reaches it.

## Why Runpod

Prices are for one card, per hour, on demand, as the public pages showed them on 2026-12-29. They change often.

| | [Runpod Pods](https://www.runpod.io/pricing) | [Google Compute Engine](https://cloud.google.com/products/compute/pricing/accelerator-optimized) | [Modal](https://modal.com/pricing) | [Verda](https://verda.com/pricing) |
|---|---|---|---|---|
| Kind | GPU cloud with an API | large cloud, also with Terraform | serverless jobs | European GPU cloud with an API |
| A mid-size card | A40, 48 GB: **0.59 USD** | L4, 24 GB (g2-standard-4): **0.71 USD** in Iowa | L4, 24 GB: **0.74 USD**, plus processor and memory | RTX A6000, 48 GB: **0.96 USD** |
| Billing | per second | on demand | per second | in steps of 10 minutes |
| Ends without your computer | yes: [deletes itself when its program ends, and a stop time](https://docs.runpod.io/pods/pod-lifecycle) | yes: [a run time after which it is deleted](https://cloud.google.com/compute/docs/instances/limit-vm-runtime) | yes: [a time limit per job, at most 24 hours](https://modal.com/docs/guide/timeouts) | we found no such setting for its machines, and a [machine that is shut down still costs](https://docs.verda.com/instances/shutdown-and-delete/) |
| Place | Europe can be chosen | Frankfurt and others, at other prices | [EU can be chosen, for 1.15 times the price](https://modal.com/docs/guide/region-selection) | Finland and Germany |
| Hard money limit | prepaid balance | [spend cap budgets](https://cloud.google.com/billing/docs/how-to/budgets) | [budget of the workspace](https://modal.com/docs/guide/budgets) | prepaid balance |
| What goes up | script and data, over HTTPS to the machine | script and data, over SSH or through a storage bucket | script and data, through Modal's Python package | script and data, over SSH |

**Runpod** was chosen because the machine can delete itself without a key and without your computer, a prepaid balance is a hard limit, and the whole job needs only plain web requests, so the factory gets no new dependency. Google is as safe in time but needs a project, a GPU quota and its own login. Modal is the simplest service, but needs its package and its way to write a script. Verda is the choice if the data must stay with a European company, but then the self-delete would have to be built.

## What was tested, and what never ran

**Tested** (`tests/test_remote.py`, 31 tests): the whole way with the provider `fake`, and with the Runpod code against a small local server that answers as Runpod's documentation describes. In those tests the real program of the machine runs as a process on the same computer. Covered: no approval, a used approval, a price above the approval, success, a script error, a timeout, a stop of the factory, a kill of the runner, a lost answer from the provider, a wrong checksum, changed files, refused data, a delete or a list that the provider refuses, wrong sizes, an unknown price or place, a stop at the last moment, a restore, and the end of the machine without any contact. By hand, once: the machine's program as administrator in a separate namespace, where the script ran as the user `nobody` and could not read the program's variables.

**Never ran:** a request to the real Runpod, a real GPU, the real image, and an upload through Runpod's web proxy. The first real job shows whether

- the image starts with our start command and its Python can run the program,
- the user `nobody` may use the graphics card,
- the proxy takes parts of 16 MB,
- Runpod names the price and the data centre as its pages say (without them the machine is deleted before anything is sent),
- the machine is gone from the Runpod page after the job, and also after you switch your computer off in the middle of one.

Start with a script that only prints the name of the card, with a limit of 10 minutes.

**Not built:** several machines at once, agents that ask for a rental themselves, other tasks on a remote machine, resuming a job from its saved units, and the way from a result file into a report. The numbers of a rented run are not in the numbers registry, because `factory reproduce` could not calculate them again on your computer. A report cannot cite them yet.

## Hosting

**Works today:** the whole factory on one other Linux machine, for example a small server. [Install](INSTALL.md) it there as on your own computer, with your Claude login on that machine, and let the services run without a login session (`loginctl enable-linger`). The web page listens only on the server itself. You reach it from your laptop through an SSH tunnel (an encrypted line through your SSH login):

```
ssh -L 7480:127.0.0.1:7480 you@server     # on the laptop, keep it open
factory-cp open                           # on the server: prints a login link when there is no Firefox
```

Open the link on the laptop. The address stays `http://factory.localhost:7480`, because the page answers to this name only. This follows from the code of the page. We have not run it between two machines.

- **Do not put the page on the internet.** It has no encryption and one user. The setting `bind` adds a network address: use it only inside a private network that encrypts, such as WireGuard.
- **Leave `noLoginFrom` empty.** With `127.0.0.1` in it, everybody with a login on the server, and every tunnel, gets in without the login of the page.
- Some actions stay in a terminal on the server, such as signing. For those you log in with SSH.

**Not built:** a hosted service, several users, encryption in the page itself, a container image or an installer for a server, and a factory whose workers run on several machines. Backups stay on the disk of the server until you copy them.

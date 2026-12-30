# Interviews with experts

A team of agents works alone until it lacks something that no document tells it: what goes wrong in practice, or which of two good ways fits this case. A question with choices does not help then, because nobody knows the right choices yet. So the team asks for a talk with a person who knows.

*Example:* the software team designs a crypto module and nobody in the project has run TLS for years. It asks for a TLS expert, goes on with a marked assumption, and does not end its design before the answers are there.

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../assets/interview-phone.svg">
<img src="../assets/interview.svg" width="900" alt="A software project from left to right. You give a charter. In design the team lacks knowledge about a crypto module and asks for an interview. A TLS expert talks with an AI interviewer and confirms short cards, and only these go back. The crypto module waits, other work goes on. In build the team asks for a decision, which you answer with one click. The core runs agents, guards, checks, records and counts costs all the time.">
</picture>
</p>

## How it goes

1. **The team asks.** Its request says what it needs to know, what each answer decides, where it has already looked, what it assumes until then, and what a mistake would cost.
2. **You decide.** Invite an expert, answer it yourself, or go on without. You choose which files the person and the interviewer may see.
3. **The expert opens a private link.** No account and nothing to install, also on a phone, in English or German. Before the start the page says who asks, what is asked, what is stored and where the text goes.
4. **An AI interviewer asks,** one question at a time, in writing. It has read the files, so it does not ask what they already say. It asks for the expert's own view first and tells the team's assumption afterwards. "I do not know" is a full answer. When a question is about a file, the file opens beside the talk with the place marked: text, tables, code changes or an image. The expert can quote a line of it in the answer.
5. **Notes grow as cards** beside the talk: a decision with its reason, a warning, an idea, an open point. At the end the expert confirms, changes or removes each one.
6. **Only confirmed cards reach the team.** It must say for each card what it did with it. If it departs from a card that must be followed, you decide.
7. **The same link shows the expert what became of each card.** They can take a card back.

The expert can stop, come back later, and go on with another device.

## Try it

`factory interview serve` starts the page. It listens on this computer only. The [control plane](../cp/README.md) shows a request among your other questions. To start a talk yourself:

```sh
bin/factory-sw interview new <project> --field "TLS" --topic "Which TLS versions should the module offer?"
bin/factory-sw interview approve <record> --who expert --role "TLS engineer"
bin/factory-sw interview serve
```

The second command prints the link. The [demo](../README.md#try-the-demo) has an example in its Security Lab, without a real talk.

An expert outside your computer needs an address that reaches it. In a private network, set `--host`. **Do not open the page to the internet as it is:** put a proxy with HTTPS in front, and set its address in `FACTORY_INTERVIEW_ORIGIN`.

## What the program holds

| Rule | How |
|---|---|
| The interviewer sees only released files | It reads copies in a folder of their own. It has no shell, no web and cannot write |
| A card rests on the words of the person | The program compares each quote with the messages, letter by letter, and refuses an invented one. A line quoted from a file does not count as their words |
| Nothing is confirmed by itself | Each card is confirmed alone, exactly as shown. The others become open points |
| Bad questions do not reach the person | Two questions in one, praise, or the team's assumption too early are refused before anybody sees them |
| No answer is lost | It is saved before it is answered. After a crash the talk goes on |
| Secrets stay out | Keys and passwords in a message are found before it is stored or sent. Not every secret looks like one |
| No AI answers for the expert | The AI judges cannot answer the request, whatever [line](HIPS.md#risk-levels-who-may-decide-what) you set |
| The cost has a limit | 15 USD for one talk, set with `FACTORY_INTERVIEW_USD` |

Each rule is a [requirement](https://otherland223.github.io/vegapunk/requirements/) with links to its code and its tests.

## Where the talk goes

- The whole talk stays in a private folder on your computer. No team reads it. `factory interview forget <record>` deletes it and keeps the cards. A backup made before still holds it.
- The text goes to Anthropic, because the interviewer is Claude.
- Confirmed cards go into the files of the project. They show the role of the person, never a name, and are public if the project is.

## What it does not do yet

- **No project has used it with a human expert so far.** It was tested with simulated experts (clear, vague, contradicting, not knowing, hostile, and one who rejects the plan), and in short real talks with an AI in the role of the expert. Three of these cost about 1 USD each.
- Only the software team asks by itself. For another team you can start a talk, and the cards come to you.
- When somebody names another expert, the next talk does not start by itself.
- You get no message when the expert arrives.
- No voice, no groups, no PDF files.

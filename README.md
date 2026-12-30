# Smallest Ask

Paste a group chat. It finds the hour that suits everyone. If there is none, it tells you **whom to ask, and for how small a change**.

> Ana: I can do Tuesday or Thursday after 6
> Ben: I work until 7 on weekdays
> Cem: Salı 18:00-19:30 arası uygunum, başka gün olmaz
> Dina: Mondays are out for me, otherwise fine

**Tuesday, 18:30 to 19:30, if Ben can come 30 minutes earlier than planned.** It also writes the message to Ben, in English, Turkish or Azerbaijani.

![The page with an answer](docs/screenshot.jpg)

Tools that look for a common time exist. [Togedule](https://arxiv.org/abs/2505.01000), a research system, uses a language model to suggest times; when nothing suits everyone it leaves out the least important people and looks again. Smallest Ask keeps everyone and looks for the smallest favour instead.

## How it works

1. **The model reads.** Each message goes to a language model alone and comes back as rules in a fixed JSON shape: free only, not free, would rather not. Any language can be used; English, Turkish and Azerbaijani are tested.
2. **Code checks the reading.** Every day and clock time in the message must appear in the rules. If one is missing, the message goes back once with that hint.
3. **Code decides.** It tries every half hour of the week. Fewest people asked wins, then fewest minutes changed, then fewest people who would rather not. No model is involved, so the same rules always give the same answer.
4. **You can correct it.** The page shows how each message was read. A correction changes the answer at once.

## Does it work?

Local 9B model, on 40 messages written and labelled before the reader saw them:

| | |
|---|---|
| Messages read exactly right, all 7 days | 33 of 40 |
| Time for each message | 4.6 seconds, of which about 2 were a slow way to reach Ollama on Windows, fixed since |

The same 20 groups of four people, a one hour meeting:

| | Right time and right people | Right time |
|---|---|---|
| Smallest Ask | **15 of 20** | **19 of 20** |
| Same model, whole chat at once | 2 of 20 | 5 of 20 |

"Right" is strict: no other time in the week asks fewer people or a smaller change. One misread message is often enough to lose it, so **read the "How each message was read" part before you write to anyone**. The check in step 2 is weak: it marked only 1 of the 7 wrong readings. Most mistakes turn a rule around ("I leave at 16:00" read as busy until 16:00) and keep the right day and hour.

After this test I fixed one of the mistakes in code ("busy 10 to 12, free the rest of the day"). The numbers above are from before that fix.

## Use it

```
pip install -r requirements.txt
ollama pull qwen3.5:9b
python -m smallest_ask.server      # http://localhost:8784
```

Nothing leaves your computer. For another model set `SMALLEST_ASK_MODEL` to `NAME@https://host/v1` (OpenAI-style API, key in `MODEL_API_KEY`) or to a Claude name such as `claude-opus-5-6` (`ant auth login`, or set `ANTHROPIC_API_KEY`; [ant CLI](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)). Then the chat is sent to that service. These two routes are written from the documentation and have not been run.

```
python -m pytest -q
python evaluate.py          # the 40 messages
python evaluate.py alone    # the model without the code
```

## Limits

- One week, half hour steps, one time zone, 2 to 12 people.
- All 124 test messages were written by one person. Real chats are messier.
- Someone who writes twice is read as one text. "Actually, not Tuesday" may go wrong.
- Someone who did not say when they are free is left out and listed.

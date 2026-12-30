"""How well are messages read, and is the final answer right?

    python evaluate.py          # 40 messages nobody tuned the prompt on, then 300 groups made from them
    python evaluate.py seen     # the 84 messages used while writing the prompt
    python evaluate.py alone    # the same model gets the whole chat and answers by itself, 20 groups
"""
import json
import random

import sys
import time
from pathlib import Path

from smallest_ask import llm
from smallest_ask.plan import DAYS, STEP, best, change, minutes, week
from smallest_ask.read import read

NAMES = "Ana Ben Cem Dina".split()
M = json.loads(Path("tests/messages.json").read_text(encoding="utf8"))
truth = {m["text"]: m["rules"] for m in M["new"]}


def groups(n, seed=5):
    rng, same_day = random.Random(seed), [m["text"] for m in M["new"] if m["about_time"]]
    return [rng.sample(same_day, 4) for _ in range(n)]


def right(slot, people, names=True):
    """A slot is right when nobody can point to a better one: as few people asked, and as small a change."""
    top = best(people)[0]
    price = lambda s: (len(s["ask"]), sum(a["minutes"] for a in s["ask"]))
    d, t, who = slot
    try:
        i = minutes(t) // STEP
        asked = {p: c for p, r in people.items() if (c := change(week(r)[d], i, 2))}
    except (ValueError, KeyError, IndexError):
        return False
    return "08:00" <= t <= "21:00" and (len(asked), sum(asked.values())) == price(top) and (not names or set(who) == set(asked))


def messages(part):
    rows, t = [], time.time()
    for m in M[part]:
        r = read(m["text"], m["today"])
        ok = week(r["rules"]) == week(m["rules"]) and r["about_time"] == m["about_time"]
        rows.append(dict(text=m["text"], ok=ok, check=r["check"], rules=r["rules"]))
        if not ok or r["check"]:
            print("ok " if ok else "BAD", m["text"], r["check"], [(x["kind"], " ".join(x["days"]), x["start"], x["end"]) for x in r["rules"]], flush=True)
    out = dict(model=llm.MODEL, messages=len(rows), read_right=sum(r["ok"] for r in rows), marked_as_doubtful=sum(bool(r["check"]) for r in rows),
               wrong_and_not_marked=sum(not r["ok"] and not r["check"] for r in rows), seconds_each=round((time.time() - t) / len(rows), 1))
    if part == "new":
        got, G = {r["text"]: r["rules"] for r in rows}, groups(300)
        hit = {True: [], False: []}
        for g in G:
            people = dict(zip(NAMES, (truth[x] for x in g)))
            s = best(dict(zip(NAMES, (got[x] for x in g))))[0]
            hit[bool(best(people)[0]["ask"])].append(right((s["day"], s["start"], [a["who"] for a in s["ask"]]), people))
        out["groups"] = dict(someone_must_be_asked=[sum(hit[True]), len(hit[True])], a_time_suits_all=[sum(hit[False]), len(hit[False])])
    print(json.dumps(out, indent=1))
    Path(f"reports/{part}.json").write_text(json.dumps(dict(summary=out, rows=rows), ensure_ascii=False, indent=1), encoding="utf8")


ALONE = """Four people write when they are free this week (Mon to Sun). Find a 1-hour meeting between 08:00 and 22:00.
If a time suits everyone, give it. If not, give the time that asks the fewest people to change their plans, and among those the smallest change in minutes, and name exactly the people who would have to change something. "Rather not" counts as free.
thinking: one short line per person with their free times, then one line that compares the candidates. Then give the answer.
ask: only people who would have to change something; an empty list if the time suits everyone."""


def alone(n=20):
    shape = dict(type="object", required=["thinking", "day", "start", "ask"], properties=dict(thinking=dict(type="string"), day=dict(type="string", enum=DAYS),
                 start=dict(type="string"), ask=dict(type="array", items=dict(type="string", enum=NAMES))))
    G = [g for g in groups(300) if all(m["today"] == "Mon" for m in M["new"] if m["text"] in g)]
    must = [g for g in G if best(dict(zip(NAMES, (truth[x] for x in g))))[0]["ask"]][:n // 2]
    free = [g for g in G if not best(dict(zip(NAMES, (truth[x] for x in g))))[0]["ask"]][:n - n // 2]
    hits, loose, broken = [], [], 0
    for g in must + free:
        people = dict(zip(NAMES, (truth[x] for x in g)))
        try:
            a = llm.ask(ALONE, "\n".join(f"{p}: {x}" for p, x in zip(NAMES, g)), shape, limit=2200)
            hits.append(right((a["day"], a["start"], a["ask"]), people))
            loose.append(right((a["day"], a["start"], a["ask"]), people, names=False))
        except ValueError:
            broken += 1
            hits.append(False)
        print(hits[-1], end=" ", flush=True)
    got = {r["text"]: r["rules"] for r in json.loads(Path("reports/new.json").read_text(encoding="utf8"))["rows"]}  # from the first command
    ours = [(best(dict(zip(NAMES, (got[x] for x in g))))[0], dict(zip(NAMES, (truth[x] for x in g)))) for g in must + free]
    ours = [[right((s["day"], s["start"], [a["who"] for a in s["ask"]]), p, names) for s, p in ours] for names in (True, False)]
    out = dict(model=llm.MODEL, someone_must_be_asked=[sum(hits[:len(must)]), len(must)], a_time_suits_all=[sum(hits[len(must):]), len(free)], right_time_whatever_the_names=[sum(loose), len(hits)], answer_not_complete=broken,
               smallest_ask_on_the_same_groups=dict(right=[sum(ours[0]), len(hits)], right_time_whatever_the_names=[sum(ours[1]), len(hits)]))
    print(json.dumps(out, indent=1))
    Path("reports/alone.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "new"
    alone() if what == "alone" else messages(what)

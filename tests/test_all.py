import json
import random
from pathlib import Path

import pytest

from smallest_ask.plan import DAYS, best, change, week
from smallest_ask.read import chat, missing, read, tidy
from smallest_ask.server import answer

R = lambda kind, days, start="00:00", end="24:00": dict(quote="", kind=kind, days=DAYS if days == "all" else days.split(), start=start, end=end)


def test_week():
    w = week([R("can", "Tue", "18:00"), R("rather_not", "Tue", "20:00", "21:00"), R("cannot", "Tue", "21:15", "22:00")])
    assert w["Mon"] == [0] * 48 and w["Tue"][35:44] == [0, 2, 2, 2, 2, 1, 1, 0, 0]
    hard = week([R("can", "Tue", "18:00"), R("rather_not", "Mon")])
    assert hard["Mon"] == [1] * 48 and hard["Tue"][20] == 0 and hard["Wed"] == [0] * 48
    assert week([]) == {d: [2] * 48 for d in DAYS}
    assert week([R("can", "Mon", "18:15", "20:00")])["Mon"][36:40] == [0, 2, 2, 2]  # a half hour that is only partly free is not free


def test_price_of_a_change():
    day = week([R("can", "Mon", "18:00", "20:00")])["Mon"]
    assert change(day, 36, 2) == 0 and change(day, 35, 2) == 30 and change(day, 38, 4) == 60 and change([0] * 48, 20, 2) == 24 * 60
    dentist = week([R("cannot", "Mon", "16:00", "17:00")])["Mon"]
    assert change(dentist, 32, 2) == 60 and change(dentist, 31, 2) == 30


def test_common_time_comes_first_and_nobody_is_bothered():
    s = best(dict(a=[R("can", "Tue Thu", "18:00")], b=[R("cannot", "Tue")], c=[]))[0]
    assert (s["day"], s["start"], s["ask"], s["unhappy"]) == ("Thu", "18:00", [], [])


def test_smallest_ask_names_one_person_and_the_minutes():
    s = best(dict(a=[R("can", "Tue", "18:00", "20:00")], b=[R("can", "Tue", "19:30")], c=[R("cannot", "Mon")]))[0]
    assert (s["day"], s["start"], s["ask"]) == ("Tue", "19:00", [dict(who="b", minutes=30, how=dict(kind="earlier", minutes=30))])


def test_rather_not_is_used_only_when_needed():
    people = dict(a=[R("can", "Mon Wed", "18:00", "19:00")], b=[R("rather_not", "Mon")])
    assert best(people)[0]["day"] == "Wed"
    people["c"] = [R("cannot", "Wed")]
    s = best(people)[0]
    assert s["day"] == "Mon" and s["unhappy"] == ["b"] and not s["ask"]


def test_best_agrees_with_trying_everything():
    rng = random.Random(3)
    for _ in range(40):
        people = {n: [R(rng.choice(["can", "cannot", "rather_not"]), " ".join(rng.sample(DAYS, rng.randint(1, 3))), f"{rng.randint(8, 14):02}:00", f"{rng.randint(15, 22)}:30") for _ in range(rng.randint(0, 2))] for n in "abc"}
        W = {p: week(r) for p, r in people.items()}
        every = min((sum(change(w[d], s, 2) > 0 for w in W.values()), sum(change(w[d], s, 2) for w in W.values())) for d in DAYS for s in range(16, 43))
        top = best(people)[0]
        assert (len(top["ask"]), sum(a["minutes"] for a in top["ask"])) == every


def test_check_finds_what_the_rules_forgot():
    assert missing("Tuesday or Thursday after 6", [R("can", "Tue", "18:00")]) == ["Thu"]
    assert missing("Tuesday after 6:30", [R("can", "Tue", "18:00")]) == ["6:30"]
    assert missing("Bazar ertəsi saat 18-dən sonra", [R("can", "Mon", "18:00")]) == []
    assert missing("Bazar ertəsi olmaz", [R("cannot", "Sun")]) == ["Mon"]
    assert missing("any day but Sunday", [R("can", "Mon Tue Wed Thu Fri Sat")]) == []
    assert missing("we are 5 people, Friday", [R("can", "Fri")]) == []


def test_check_is_quiet_on_right_answers():
    seen = json.loads((Path(__file__).parent / "messages.json").read_text(encoding="utf8"))["seen"]
    assert sum(bool(missing(m["text"], m["rules"])) for m in seen) <= 1


def test_a_wrong_reading_goes_back_once():
    asked = []

    def ask(text):
        asked.append(text)
        return dict(about_time=True, rules=[R("can", "Tue" if len(asked) == 1 else "Tue Thu", "18:00")])
    r = read("Tuesday or Thursday after 6", ask=ask)
    assert r["check"] == [] and r["rules"][0]["days"] == ["Tue", "Thu"] and "Thu" in asked[1] and len(asked) == 2
    stubborn = read("Tuesday or Thursday after 6", ask=lambda t: dict(about_time=True, rules=[R("can", "Tue", "18:00")]))
    assert stubborn["check"] == ["Thu"]


def test_tidy():
    assert tidy([R("cannot", "Mon"), R("can", "Tue Wed Thu Fri Sat Sun")]) == [R("cannot", "Mon")]
    assert tidy([R("cannot", "Sun"), R("rather_not", "Sun")]) == [R("rather_not", "Sun")]
    busy = R("cannot", "Thu", "10:00", "12:00")
    assert tidy([busy, R("can", "Thu", "00:00", "10:00"), R("can", "Thu", "12:00")]) == [busy]
    assert len(tidy([busy, R("can", "Thu", "15:00")])) == 2
    assert tidy([R("can", "Mon", "25:00"), R("can", ""), R("can", "Mon", "18:00", "09:00")]) == []


def test_chat_lines():
    got = chat("[12/30/26, 19:02] Ana: Tue after 6\n30.12.2026 19:05 - Ben: not Monday\nbut Friday ok\nAna: or Wed\nhttp://x.y")
    assert got["Ben"] == "not Monday but Friday ok" and got["Ana"].startswith("Tue after 6 or Wed")
    assert chat("Cem: 18:30'dan sonra") == dict(Cem="18:30'dan sonra") and chat("no names here") == {}


def test_server_answer_checks_its_input():
    with pytest.raises(ValueError):
        answer(dict(a=[]), dict(length=5))
    with pytest.raises(ValueError):
        answer(dict(a=[]), dict(length=120, earliest="09:00", latest="10:00"))
    assert answer(dict(a=[]), {})["slots"][0]["ask"] == []

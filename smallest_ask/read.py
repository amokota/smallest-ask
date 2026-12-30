"""One chat message in, availability rules out. The model reads, code checks what it wrote and sends it back once."""
import re

from . import llm
from .plan import DAYS

SCHEMA = dict(type="object", additionalProperties=False, required=["about_time", "rules"], properties=dict(
    about_time=dict(type="boolean", description="false if the message says nothing about when the person is free"),
    rules=dict(type="array", items=dict(type="object", additionalProperties=False, required=["quote", "kind", "days", "start", "end"], properties=dict(
        quote=dict(type="string"), kind=dict(type="string", enum=["can", "cannot", "rather_not"]),
        days=dict(type="array", items=dict(type="string", enum=DAYS)), start=dict(type="string"), end=dict(type="string"))))))
SYSTEM = """Turn one chat message about when a person is free into rules. The message may be in any language.
kind: "can" = the person is free ONLY then (use it when they list the times that work). "cannot" = busy or impossible then, free otherwise. "rather_not" = possible but not liked, or could be moved; then add no "cannot" for the same time.
days: Mon Tue Wed Thu Fri Sat Sun; list every day the rule covers ("any day" = all seven, "weekdays" = Mon-Fri).
start, end: 24-hour HH:MM. Whole day = 00:00 to 24:00. "after 6" = 18:00 to 24:00. "before 3pm" = 00:00 to 15:00. A bare hour from 1 to 9 is in the afternoon or evening, unless the message says morning.
"I finish at 4", "I work until 4" = busy BEFORE 16:00, free after. "I leave at 6" = busy AFTER 18:00. "nothing before X" = cannot 00:00 to X.
"Everything else is fine" adds no rule. No limits at all ("any time", "whenever") = empty list, about_time true.
A message that says nothing about when the person is free = empty list, about_time false.
quote: the exact words of the message behind the rule.
Turkish: Pazartesi Mon, Salı Tue, Çarşamba Wed, Perşembe Thu, Cuma Fri, Cumartesi Sat, Pazar Sun. Azerbaijani: Bazar ertəsi Mon, Çərşənbə axşamı Tue, Çərşənbə Wed, Cümə axşamı Thu, Cümə Fri, Şənbə Sat, Bazar Sun.
"today", "tomorrow" and "tonight" count from the day given as today.
Example: "No Fridays, and Monday I finish at 4" -> cannot Fri 00:00-24:00; cannot Mon 00:00-16:00.
Example: "Wed after 5 suits me" -> can Wed 17:00-24:00."""

# day names people write; longest first, so that "bazar ertəsi" (Monday) is not read as "bazar" (Sunday)
NAMES = [("bazar ertəsi", "Mon"), ("çərşənbə axşamı", "Tue"), ("cümə axşamı", "Thu"), ("pazartesi", "Mon"), ("cumartesi", "Sat"), ("çərşənbə", "Wed"), ("çarşamba", "Wed"), ("perşembe", "Thu"),
         ("wednesday", "Wed"), ("thursday", "Thu"), ("saturday", "Sat"), ("tuesday", "Tue"), ("monday", "Mon"), ("friday", "Fri"), ("sunday", "Sun"), ("şənbə", "Sat"), ("pazar", "Sun"), ("bazar", "Sun"),
         ("salı", "Tue"), ("cuma", "Fri"), ("cümə", "Fri"), ("thu", "Thu"), ("mon", "Mon"), ("tue", "Tue"), ("wed", "Wed"), ("fri", "Fri"), ("sat", "Sat"), ("sun", "Sun")]
CLOCK = re.compile(r"(?<![\d.:/])([01]?\d|2[0-4])(?:[:.]([0-5]\d))?\s*(am|pm)?(?![\d:/%])", re.I)
NOT_TIMES = re.compile(r"\d+\s*(?:people|person|min|hour|hr|day|week|kişi|dakika|saatlik|gün|hafta|nəfər|dəqiqə|həftə|km|euro|lira|manat|[€$₺₼])", re.I)


def lower(s):
    return s.replace("İ", "i").replace("I", "ı" if re.search("[ışğəİŞĞƏ]", s) else "i").lower()


def named(message):
    """Clock times and days a careful reader would expect to see again in the rules."""
    s, days = lower(message), set()
    for name, day in NAMES:
        s, n = re.subn(rf"\b{name}(?!\w{{6,}})", " ", s) if len(name) > 3 else re.subn(rf"\b{name}s?\b", " ", s)
        if n:
            days.add(day)
    times = [(int(h), int(m or 0), (half or "").lower()) for h, m, half in CLOCK.findall(NOT_TIMES.sub(" ", s))]
    return days, times


def missing(message, rules):
    """What the message names and the rules do not."""
    days, times = named(message)
    used = {r[k] for r in rules for k in ("start", "end")}
    out = []
    for h, m, half in times:
        hours = {h % 12 + (12 if half == "pm" else 0)} if half else {h, h + 12} if h < 12 else {h, h - 12} if h == 12 else {h}
        if not used & {f"{x:02}:{m:02}" for x in hours}:
            out.append(f"{h}:{m:02}{half}")
    in_rules = {d for r in rules for d in r["days"]}
    if days - in_rules and in_rules != set(DAYS) - days:  # "any day but Sunday" may come back as the other six
        out += sorted(days - in_rules, key=DAYS.index)
    return out


def tidy(rules):
    """Drops rules that cannot be used and two habits of small models."""
    ok = []
    for r in rules:
        good = all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d|24:00|23:59", r[k]) for k in ("start", "end"))
        if good and r["days"] and r["start"] < r["end"]:
            ok.append(dict(r, end="24:00" if r["end"] == "23:59" else r["end"], days=[d for d in DAYS if d in r["days"]]))
    whole = lambda r: (r["start"], r["end"]) == ("00:00", "24:00")
    no, can = [r for r in ok if r["kind"] != "can"], [r for r in ok if r["kind"] == "can"]
    # "the other days are fine" written as a rule of its own says nothing new
    if no and can and all(map(whole, can)) and {d for r in ok for d in r["days"]} == set(DAYS):
        ok = no
    # "busy 10 to 12, free the rest of the day": the free part must not close all other days
    if any(r["kind"] == "cannot" for r in no) and can:
        shut = {d: sorted((r["start"], r["end"]) for r in ok if d in r["days"] and r["kind"] != "rather_not") for r in can for d in r["days"]}
        full = lambda parts: parts[0][0] == "00:00" and parts[-1][1] == "24:00" and all(a[1] == b[0] for a, b in zip(parts, parts[1:]))
        if all(len(p) > 1 and full(p) for p in shut.values()) and set(shut) == {d for r in no if r["kind"] == "cannot" for d in r["days"]}:
            ok = no
    soft = {(d, r["start"], r["end"]) for r in ok if r["kind"] == "rather_not" for d in r["days"]}
    return [r for r in ok if not (r["kind"] == "cannot" and all((d, r["start"], r["end"]) in soft for d in r["days"]))]


def read(message, today="Mon", ask=None):
    """today: Mon to Sun, for words like "tomorrow". Returns dict(rules, about_time, check). check lists what the message names but the rules still lack."""
    ask = ask or (lambda text: llm.ask(f"{SYSTEM}\nToday is {today}.", text, SCHEMA))
    message = message.strip()[:600]
    first = ask(message)
    rules = tidy(first["rules"])
    gone = missing(message, rules) if first["about_time"] or rules else []
    if gone:
        again = ask(f"{message}\n\n(Your last rules did not contain: {', '.join(gone)}. Read the message again.)")
        better = tidy(again["rules"])
        still = missing(message, better)
        if len(still) < len(gone):
            first, rules, gone = again, better, still
    return dict(rules=rules, about_time=bool(first["about_time"] or rules), check=gone)


LINE = re.compile(r"^\s*(?:\[?\d{1,4}[./-]\d{1,2}[./-]\d{1,4},?\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AP]M)?\]?\s*[-–]?\s*)?([^:\n]{1,30}?)\s*:\s+(.+)$")


def chat(text):
    """{name: message} from a pasted chat. Several messages of one person are joined."""
    out, last = {}, None
    for line in text.splitlines():
        m = LINE.match(line.replace("\u200e", ""))
        if m and not re.search(r"\d", m[1]):
            last = m[1].strip()
            out[last] = (out[last] + " " if last in out else "") + m[2].strip()
        elif last and line.strip():
            out[last] += " " + line.strip()
    return out

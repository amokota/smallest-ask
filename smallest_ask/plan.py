"""Rules in, best meeting out. No language model here: the same rules always give the same answer."""
DAYS = "Mon Tue Wed Thu Fri Sat Sun".split()
STEP = 30
WHOLE_DAY = 24 * 60  # price of asking someone to open a day that is closed for them


def minutes(clock):
    h, m = clock.split(":")
    return int(h) * 60 + int(m)


def clock(t):
    return f"{t // 60:02}:{t % 60:02}"


def week(rules):
    """{day: 48 half hours}, each 2 = free, 1 = would rather not, 0 = not free. A "can" rule means free ONLY then,
    but "Tuesday suits me, other days are hard" keeps the other days possible."""
    out = {d: [2] * 48 for d in DAYS}
    if any(r["kind"] == "can" for r in rules):
        out = {d: [0] * 48 for d in DAYS}
    named = {d for r in rules if r["kind"] == "can" for d in r["days"]}
    for kind, value in (("can", 2), ("rather_not", 1), ("cannot", 0)):
        for r in rules:
            if r["kind"] != kind:
                continue
            a, b = minutes(r["start"]), minutes(r["end"])
            # free only if the whole half hour is free, busy if any part of it is busy
            cells = range(-(-a // STEP), b // STEP) if kind == "can" else range(a // STEP, -(-b // STEP))
            for d in r["days"]:
                for i in cells:
                    if 0 <= i < 48 and not (kind == "rather_not" and out[d][i] == 0 and d in named):
                        out[d][i] = value
    return out


def change(day, first, length):
    """Smallest number of minutes this person must free up next to their own free time, or a whole day if there is none."""
    need = range(first, first + length)
    if all(day[i] for i in need):
        return 0
    best, i = WHOLE_DAY, 0
    while i < 48:
        if not day[i]:
            i += 1
            continue
        j = i
        while j < 48 and day[j]:
            j += 1
        a, b = min(i, first), max(j, first + length)  # stretch this free block until it covers the meeting
        best = min(best, STEP * sum(1 for k in range(a, b) if not day[k]))
        i = j
    return best


def best(people, length=60, earliest="08:00", latest="22:00", show=3):
    """people: {name: rules}. Returns the best slots: nobody asked beats one person asked, then the smallest change,
    then the fewest people who would rather not, then the earliest time."""
    weeks, n = {p: week(r) for p, r in people.items()}, -(-length // STEP)
    found = []
    for di, d in enumerate(DAYS):
        for s in range(-(-minutes(earliest) // STEP), minutes(latest) // STEP - n + 1):
            ask = {p: c for p, w in weeks.items() if (c := change(w[d], s, n))}
            unhappy = [p for p, w in weeks.items() if p not in ask and 1 in w[d][s:s + n]]
            found.append((len(ask), sum(ask.values()), len(unhappy), di, s, ask, unhappy))
    found.sort(key=lambda x: x[:5])
    picked = []
    for f in found:  # three different suggestions, not three half hours of the same evening
        if len(picked) < show and all(f[3] != p[3] or set(f[5]) != set(p[5]) for p in picked):
            picked.append(f)
    return [dict(day=DAYS[f[3]], start=clock(f[4] * STEP), end=clock(f[4] * STEP + length), unhappy=f[6],
                 ask=[dict(who=p, minutes=c, how=how(weeks[p][DAYS[f[3]]], f[4], n, c)) for p, c in f[5].items()]) for f in picked]


def how(day, first, n, cost):
    """What exactly this person would have to change."""
    if cost >= WHOLE_DAY or not any(day):
        return dict(kind="day")
    before, after = any(day[:first + 1]) and day[first], day[first + n - 1]
    if after and not before:
        return dict(kind="earlier", minutes=cost)
    if before and not after:
        return dict(kind="longer", minutes=cost)
    if not any(day[first:]):
        return dict(kind="longer", minutes=cost)
    if not any(day[:first + n]):
        return dict(kind="earlier", minutes=cost)
    return dict(kind="gap", minutes=cost)

"""Generate the synthetic sample: invented forum and support-call texts about drugs and side effects.

Everything here is invented. No real person, conversation or record is used, and the pairs that
come out as reported more often than expected are there because the weights below put them there;
half of the mentions draw a side effect at random, as background.
The texts are put together from sentence templates and two small vocabularies (drugs and side
effects); the rows an extraction model would return are written from the same templates, so they
are exact. Run it from the repository root:

    uv run python data/generate_sample.py

It writes data/sample/*.parquet (reports, drug_mentions, event_mentions, graph_nodes,
graph_edges) and tests/recorded_answers.json. The same seed always gives the same files.

The kinds of mention (the assertion), and the texts that test a counting rule:

- experienced: the writer or another person has the event, and the text ties it to the drug.
- experienced_drug_unsure: it happened, the drug is only suspected, or either of two drugs.
- unclear_if_happened: the text is not sure it happened.
- feared_or_asked: feared, asked about or read about. Some of these name an event that no other
  text reports for that drug (FEARED), so that counting them changes what the app shows.
- conditional: it would happen only under a condition.
- denied: the text says it did not happen; the denial is about the drug it names.
- no event at all: questions, dosing, praise.
- untied: an event the text ties to no drug (UNTIED); it must make no pair.
- not this drug: the event happened and the text says the drug is not the cause (NOT_THIS_DRUG).
- two people: two people, each with a drug and an event; they must not be crossed (TWO_PEOPLE).
- one event drug: a drug only ever reported with one event, so one cell of its 2x2 table is empty.
- same twice: a text that names one pair twice; it counts once.
"""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from adverse_drug_event_discovery.jobs import REGISTRY, call_run
from adverse_drug_event_discovery.schemas import DRUG_MENTIONS, EVENT_MENTIONS, REPORTS

SEED = 20261227
N_TEXTS = 1200
REPO = Path(__file__).resolve().parent.parent

# How many texts of each kind (they add up to N_TEXTS).
MIX = {
    "experienced": 380,
    "another_person": 120,
    "drug_unsure": 100,
    "unclear": 50,
    "feared": 110,
    "conditional": 60,
    "denied": 119,
    "untied": 30,
    "not_this_drug": 20,
    "two_people": 4,
    "no_ade": 192,
    "same_twice": 4,
    "two_people_common": 6,
    "one_event_drug": 4,
    "fixed_denial": 1,
}

# In this share of the mentions the side effect is any of the list, whatever the drug: background,
# so that a side effect is not only reported with the drug it is weighted for.
BACKGROUND_SHARE = 0.5

# The events of the two-people texts stay out of the background, so that the crossed pairs
# (gabapentin with cold hands, metoprolol with a metallic taste) are reported nowhere.
APART = {"cold hands", "metallic taste"}

# An adverse event that people in the sample only fear or ask about for that drug, never report.
FEARED = {"atorvastatin": "memory loss", "omeprazole": "broken bones", "sertraline": "hair loss"}
FEARED_SHARE = 0.5  # of the feared-or-asked texts about one of these drugs

# drug -> (weight, [(side effect, weight), ...]). The weights make some drugs and some
# drug-side effect pairs much more common than others, so the pair analyses show a pattern.
# fmt: off
DRUGS: dict[str, tuple[int, list[tuple[str, int]]]] = {
    "metformin": (12, [("nausea", 9), ("diarrhea", 7), ("stomach pain", 3), ("loss of appetite", 4), ("metallic taste", 2)]),
    "ibuprofen": (12, [("stomach pain", 9), ("heartburn", 6), ("nausea", 2), ("dizziness", 1)]),
    "lisinopril": (10, [("dry cough", 14), ("dizziness", 3), ("headache", 1), ("rash", 1)]),
    "atorvastatin": (10, [("muscle pain", 10), ("joint pain", 3), ("fatigue", 2)]),
    "sertraline": (9, [("nausea", 5), ("insomnia", 4), ("sweating", 3), ("dry mouth", 2), ("headache", 2)]),
    "amoxicillin": (8, [("rash", 9), ("diarrhea", 5), ("itching", 2), ("hives", 2), ("nausea", 2)]),
    "prednisone": (6, [("weight gain", 8), ("insomnia", 5), ("anxiety", 2), ("sweating", 2), ("blurred vision", 1)]),
    "amlodipine": (6, [("swollen ankles", 10), ("dizziness", 3), ("headache", 2), ("palpitations", 1), ("fatigue", 1)]),
    "gabapentin": (6, [("drowsiness", 8), ("dizziness", 6), ("blurred vision", 2), ("weight gain", 2)]),
    "tramadol": (6, [("nausea", 6), ("drowsiness", 5), ("constipation", 5), ("dizziness", 3), ("vomiting", 2), ("dry mouth", 1)]),
    "omeprazole": (5, [("headache", 4), ("diarrhea", 3), ("nausea", 2), ("constipation", 2)]),
    "warfarin": (5, [("bruising", 12), ("headache", 1), ("hair loss", 1)]),
    "naproxen": (5, [("heartburn", 6), ("stomach pain", 4), ("headache", 2), ("itching", 1)]),
    "citalopram": (4, [("nausea", 5), ("dry mouth", 3), ("drowsiness", 3), ("insomnia", 2), ("sweating", 2)]),
    "losartan": (4, [("dizziness", 6), ("fatigue", 3), ("headache", 2), ("cold hands", 2)]),
    "metoprolol": (4, [("fatigue", 7), ("dizziness", 3), ("vivid dreams", 2)]),
    "ciprofloxacin": (4, [("tendon pain", 7), ("diarrhea", 4), ("nausea", 3), ("rash", 1)]),
    "Zyrtec": (4, [("drowsiness", 8), ("dry mouth", 4), ("headache", 1)]),
    "levothyroxine": (3, [("palpitations", 5), ("hair loss", 3), ("tremor", 3), ("insomnia", 3), ("sweating", 2)]),
    "simvastatin": (3, [("muscle pain", 8), ("joint pain", 2), ("headache", 1)]),
    "azithromycin": (3, [("diarrhea", 7), ("stomach pain", 3), ("vomiting", 3), ("nausea", 3)]),
    "Prozac": (3, [("insomnia", 5), ("anxiety", 4), ("nausea", 3), ("loss of appetite", 3), ("headache", 2)]),
    "Xanax": (3, [("drowsiness", 7), ("fatigue", 3), ("dizziness", 2)]),
    "Ventolin": (2, [("tremor", 8), ("palpitations", 4), ("headache", 2)]),
    "Singulair": (2, [("vivid dreams", 6), ("headache", 3), ("anxiety", 2)]),
}
# fmt: on
DRUG_NAMES = list(DRUGS)
DRUG_WEIGHTS = [weight for weight, _ in DRUGS.values()]

# A few side effects read better with an article ("a rash"); the extracted text is the bare name.
ARTICLE = {"rash": "a ", "headache": "a ", "dry cough": "a ", "tremor": "a "}

WHEN = ["last week", "two weeks ago", "a few days ago", "after my operation", "last month"]
ONSET = ["a day later", "within a few hours", "by the weekend", "two days in"]
DURATION = ["a few days", "two weeks", "six weeks", "three months", "about a year"]
TAILS = ["", "", "", " Anyone else?", " Not great.", " I might ring the pharmacy.", " Thanks."]

# Templates. {d} is a drug, {a} a side effect with its article, {t} the bare side effect.
# {d1}, {d2}, {a1}, {a2}, {t1}, {t2} are the two drugs and two side effects of the longer texts.
# fmt: off
EXPERIENCED = [
    "I started {d} {when} and {onset} I developed {a}. Is this normal?",
    "Since I began taking {d} I keep getting {a}.",
    "Every time I take {d} I end up with {a}.",
    "Hi, I am calling about my {d}. Ever since the first dose I have had {a} and I would like to know whether I should stop.",
    "Took {d} this morning and about an hour later I had {a}.",
    "The {d} is working for my condition but it gives me {a} every single day.",
    "I have been on {d} for {dur} and the {t} just keeps getting worse.",
    "Support call: caller reports {a} after starting {d}. Advised to contact the prescriber.",
    "Switched to {d} {when} and now I have {a}. Going back to my old tablets.",
    "My doctor put me on {d} and I have had {a} ever since.",
    "{T} ever since I started {d}. Anyone else had this?",
    "{D} gives me {a}, no doubt about it.",
]
EXPERIENCED_TWO_EVENTS = [
    "After starting {d} I developed {a1} and {a2}. Should I call my doctor?",
    "Lately {d} gives me {a1} and also {a2}.",
    "Two weeks on {d}: {a1} the first days, now {a2} as well.",
]
TWO_DRUGS_ONE_CAUSE = [
    "I take {d1} and {d2} together. Since I added the {d2} I have had {a}.",
    "I take {d1} every morning and {d2} at night. The {t} started after the {d2}, never with the {d1}.",
]
TWO_DRUGS_EITHER = [
    "I am on {d1} and {d2} and since starting them both I have had {a}, so it could be either one.",
]
DENIED = [
    "I have been on {d} for {dur} and I have had no {t} at all.",
    "Worried about {t} with {d}, but nothing so far. No {t} at all.",
    "Doctor asked if {d} gives me any {t}. It does not, I have been fine.",
    "Good news: I started {d} {when} and did not get any {t}.",
    "Caller says the {d} has not caused {t}; no side effects reported.",
]
DENIED_TWO_EVENTS = [
    "No {t1} or {t2} on {d} so far, which surprised me.",
]
DRUG_UNSURE = [
    "I think the {t} might be from the {d}, but I am not sure.",
    "Not certain, but maybe {d} is behind my {t}? It started around the same time.",
    "Could my {t} be caused by {d}? I have had it on and off since I started.",
    "Perhaps it is the {d}, but I have been having {a} lately and cannot tell why.",
    "Caller wonders whether {d} is the reason for the {t}; no one has confirmed it yet.",
]
FEARED_OR_ASKED = [
    "I'm worried {d} might cause {a}. Has anyone had that?",
    "I read online that {d} can cause {a}. Should I be concerned?",
    "The leaflet for {d} lists {t} as a side effect. I am about to start it and wondering what to expect.",
    "Starting {d} tomorrow. What if I get {a}? Should I take it with food?",
    "My pharmacist said {d} could cause {a} in some people.",
    "{T} from {d}? That is what I am afraid of before my first dose.",
]
UNCLEAR = [
    "I may have had {a} after {d}, I honestly cannot remember.",
    "Not sure whether that was {a} or nothing, the day I took {d}.",
    "Caller is not sure whether she had any {t} on {d}.",
    "My mum thinks she might have had some {t} on {d}, but it is hard to say.",
    "Did I have {a} on {d}? It was very faint, if it was there at all.",
]
CONDITIONAL = [
    "The pharmacist told me that if I take {d} on an empty stomach I will get {a}.",
    "If I take {d} with grapefruit juice I will probably get {a}, so I avoid it.",
    "My doctor said {a} could only happen if I take {d} together with alcohol.",
    "The leaflet says {d} causes {t} only if the dose is doubled.",
    "If I ever need to stop {d} suddenly, I was warned I might get {a}.",
]
ANOTHER_PERSON = [
    "My mum gets {a} from {d}. Does anyone know if there is an alternative?",
    "My husband's {d} gives him {a} that will not go away.",
    "My son started {d} last week and has had {a} ever since.",
    "A friend of mine stopped taking {d} because of {a}.",
    "Caller says her father developed {a} after starting {d}.",
]
NO_ADE_ONE_DRUG = [
    "Can I take {d} with food or does it have to be on an empty stomach?",
    "How long does {d} take to start working?",
    "Is it fine to have coffee while I am on {d}?",
    "My doctor said to take {d} twice a day. Is it fine to take it at breakfast and dinner?",
    "What time of day do you take your {d}? I keep forgetting my evening dose.",
    "Support call: caller asks how to store {d} and whether it can be kept in the fridge.",
    "Does the pharmacy sell {d} in larger packs?",
    "Honestly my {d} has been great, no complaints and I would recommend asking your doctor about it.",
    "Three months on {d} and I feel so much better. Thank you all for the advice.",
    "Just wanted to say the {d} is working well and the nurse was really kind on the phone.",
    "I have been on {d} for {dur} and my check-up went fine.",
]
NO_ADE_TWO_DRUGS = [
    "Can I take {d1} and {d2} on the same day or should I space them out?",
    "I take {d1} in the morning and {d2} in the evening. Is that a good order?",
]
NO_ADE_NO_DRUG = [
    "Does anyone know when the pharmacy opens on Sunday?",
    "Can someone explain how to use the spacer with my inhaler?",
    "I need to book a repeat prescription review. Who do I call?",
    "How do I read the expiry date on the box?",
    "Is there a way to get my prescriptions delivered?",
    "Where can I find a pill organiser that has a week of compartments?",
    "Support call: caller wants to change the pharmacy on their account.",
    "Does anyone have tips for remembering to take tablets every day?",
]
# an event tied to no drug, in a counted report (the first) or in none (the second)
UNTIED = [
    "{D} gives me {a}. I also had hiccups at the weekend.",
    "I had hiccups yesterday. Is it fine to have coffee while I am on {d}?",
]
NOT_THIS_DRUG = [
    "{D} gives me {a}. The sunburn is not from the {d}, that was the beach.",
]
TWO_PEOPLE = [
    "My husband takes metoprolol and gets cold hands, and I take gabapentin and get a metallic taste.",
    "I take gabapentin and get a metallic taste; my husband takes metoprolol and gets cold hands.",
    "We compared notes: metoprolol gives my wife cold hands, gabapentin gives me a metallic taste.",
    "Two of us calling: she has cold hands from metoprolol, he has a metallic taste from gabapentin.",
]
# a drug that is only ever reported with one common event: an empty cell in its 2x2 table
ONE_EVENT_DRUG = [
    "Allopurinol gives me {a}.",
    "Since I began taking allopurinol I keep getting {a}.",
    "Every time I take allopurinol I end up with {a}.",
    "My doctor put me on allopurinol and I have had {a} ever since.",
]
# the same with common drugs and events, which other texts do tie crosswise: such a report has the
# drug and the event of a listed pair without tying them
TWO_PEOPLE_COMMON = [
    "My husband takes lisinopril and gets a dry cough, and I take metformin and get nausea.",
    "I take metformin and get nausea; my husband takes lisinopril and gets a dry cough.",
]
# one text that names the same pair twice: it counts once
SAME_TWICE = [
    "Metformin gives me nausea in the morning, and the nausea from metformin is back at night.",
    "I had nausea after my first metformin and nausea again after the second.",
]
FIXED_DENIAL = "Caller says the warfarin has not caused hair loss; no side effects reported."
# fmt: on


def _drug(rng: random.Random, exclude: str = "") -> str:
    while True:
        drug = rng.choices(DRUG_NAMES, weights=DRUG_WEIGHTS)[0]
        if drug != exclude:
            return drug


def _ade(rng: random.Random, drug: str, exclude: str = "") -> str:
    if rng.random() < BACKGROUND_SHARE:
        everything = sorted({ade for _, effects in DRUGS.values() for ade, _ in effects} - APART)
        return rng.choice([ade for ade in everything if ade != exclude])
    options = [(ade, weight) for ade, weight in DRUGS[drug][1] if ade != exclude]
    return rng.choices([ade for ade, _ in options], weights=[w for _, w in options])[0]


def _phrase(ade: str) -> str:
    return ARTICLE.get(ade, "") + ade


def _capital(name: str) -> str:
    return name[0].upper() + name[1:]


def _written(name: str, text: str) -> str:
    """The name as the text writes it (a sentence may start with a capital letter)."""
    return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE).group(0)


def _spec(
    text: str,
    drugs: list[str],
    events: list[tuple[str, str, list[str]]],
) -> dict:
    """One text with the answer an extraction model would give for it.

    events are (side effect, assertion, the drugs the text ties it to).
    """
    ordered = sorted(drugs, key=lambda name: text.lower().index(name.lower()))
    return {
        "text": text,
        "answer": {
            "drugs": [{"name": _written(name, text)} for name in ordered],
            "events": [
                {
                    "name": _written(ade, text),
                    "assertion": assertion,
                    "drugs": [_written(name, text) for name in tied],
                }
                for ade, assertion, tied in events
            ],
        },
    }


def _fill(rng: random.Random, template: str, drug: str, ade: str) -> str:
    return template.format(
        d=drug,
        D=_capital(drug),
        a=_phrase(ade),
        t=ade,
        T=_capital(ade),
        when=rng.choice(WHEN),
        onset=rng.choice(ONSET),
        dur=rng.choice(DURATION),
    )


def _single(rng: random.Random, templates: list[str], assertion: str) -> dict:
    """A text about one drug and one side effect with a given assertion."""
    drug = _drug(rng)
    ade = _ade(rng, drug)
    if assertion == "feared_or_asked" and drug in FEARED and rng.random() < FEARED_SHARE:
        ade = FEARED[drug]
    text = _fill(rng, rng.choice(templates), drug, ade) + rng.choice(TAILS)
    return _spec(text, [drug], [(ade, assertion, [drug])])


def _experienced(rng: random.Random) -> dict:
    roll = rng.random()
    if roll < 0.12:  # one drug, two events
        drug = _drug(rng)
        first = _ade(rng, drug)
        second = _ade(rng, drug, exclude=first)
        template = rng.choice(EXPERIENCED_TWO_EVENTS)
        text = template.format(d=drug, a1=_phrase(first), a2=_phrase(second))
        events = [(first, "experienced", [drug]), (second, "experienced", [drug])]
        return _spec(text, [drug], events)
    if roll < 0.28:  # two drugs, one event
        second = _drug(rng)
        first = _drug(rng, exclude=second)
        ade = _ade(rng, second)
        if rng.random() < 0.6:  # the text says which drug it is
            template, kind, tied = rng.choice(TWO_DRUGS_ONE_CAUSE), "experienced", [second]
        else:  # the text cannot tell them apart
            template, kind = rng.choice(TWO_DRUGS_EITHER), "experienced_drug_unsure"
            tied = [first, second]
        text = template.format(d1=first, d2=second, a=_phrase(ade), t=ade)
        return _spec(text, [first, second], [(ade, kind, tied)])
    return _single(rng, EXPERIENCED, "experienced")


def _denied(rng: random.Random) -> dict:
    if rng.random() < 0.2:
        drug = _drug(rng)
        first = _ade(rng, drug)
        second = _ade(rng, drug, exclude=first)
        text = rng.choice(DENIED_TWO_EVENTS).format(d=drug, t1=first, t2=second)
        return _spec(text, [drug], [(first, "denied", [drug]), (second, "denied", [drug])])
    return _single(rng, DENIED, "denied")


def _beside(rng: random.Random, templates: list[str], other: str) -> dict:
    """A text with a tied event and another the text ties to no drug."""
    drug = _drug(rng)
    ade = _ade(rng, drug)
    template = rng.choice(templates)
    text = _fill(rng, template, drug, ade) + rng.choice(TAILS)
    events = [(other, "experienced", [])]
    if "{a}" in template:
        events.insert(0, (ade, "experienced", [drug]))
    return _spec(text, [drug], events)


def _two_people(rng: random.Random) -> dict:
    text = rng.choice(TWO_PEOPLE) + rng.choice(TAILS)
    events = [
        ("cold hands", "experienced", ["metoprolol"]),
        ("metallic taste", "experienced", ["gabapentin"]),
    ]
    return _spec(text, ["metoprolol", "gabapentin"], events)


def _no_ade(rng: random.Random, no_drug_texts: list[str]) -> dict:
    roll = rng.random()
    if no_drug_texts and roll < 0.05:
        return _spec(no_drug_texts.pop(), [], [])
    if roll < 0.25:
        second = _drug(rng)
        first = _drug(rng, exclude=second)
        text = rng.choice(NO_ADE_TWO_DRUGS).format(d1=first, d2=second)
        return _spec(text + rng.choice(TAILS), [first, second], [])
    drug = _drug(rng)
    text = rng.choice(NO_ADE_ONE_DRUG).format(d=drug, dur=rng.choice(DURATION))
    return _spec(text + rng.choice(TAILS), [drug], [])


def _make_text(rng: random.Random, kind: str, no_drug_texts: list[str]) -> dict:
    singles = {
        "another_person": (ANOTHER_PERSON, "experienced"),
        "drug_unsure": (DRUG_UNSURE, "experienced_drug_unsure"),
        "unclear": (UNCLEAR, "unclear_if_happened"),
        "feared": (FEARED_OR_ASKED, "feared_or_asked"),
        "conditional": (CONDITIONAL, "conditional"),
    }
    if kind in singles:
        return _single(rng, *singles[kind])
    if kind == "experienced":
        return _experienced(rng)
    if kind == "denied":
        return _denied(rng)
    if kind == "untied":
        return _beside(rng, UNTIED, "hiccups")
    if kind == "not_this_drug":
        return _beside(rng, NOT_THIS_DRUG, "sunburn")
    if kind == "two_people":
        return _two_people(rng)
    if kind == "two_people_common":
        text = rng.choice(TWO_PEOPLE_COMMON) + rng.choice(TAILS)
        events = [
            ("dry cough", "experienced", ["lisinopril"]),
            ("nausea", "experienced", ["metformin"]),
        ]
        return _spec(text, ["lisinopril", "metformin"], events)
    if kind == "same_twice":
        text = rng.choice(SAME_TWICE) + rng.choice(TAILS)
        spec = _spec(text, ["metformin"], [("nausea", "experienced", ["metformin"])])
        spec["answer"]["events"] *= 2
        return spec
    if kind == "one_event_drug":
        text = rng.choice(ONE_EVENT_DRUG).format(a="nausea") + rng.choice(TAILS)
        return _spec(text, ["allopurinol"], [("nausea", "experienced", ["allopurinol"])])
    if kind == "fixed_denial":
        return _spec(FIXED_DENIAL, ["warfarin"], [("hair loss", "denied", ["warfarin"])])
    return _no_ade(rng, no_drug_texts)


def _places(name: str, text: str) -> list[tuple[int, int]]:
    return [m.span() for m in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE)]


def _rows(text_id: str, spec: dict) -> tuple[list[dict], list[dict]]:
    """The mention rows of one generated text: the sample tables."""
    text, answer = spec["text"], spec["answer"]
    drugs = [
        {"text_id": text_id, "drug": drug["name"], "start_offset": start, "end_offset": end}
        for drug in answer["drugs"]
        for start, end in _places(drug["name"], text)
    ]
    events = []
    seen: dict[str, int] = {}
    for event in answer["events"]:
        key = event["name"].lower()
        places = _places(event["name"], text)
        start, end = places[min(seen.get(key, 0), len(places) - 1)]
        seen[key] = seen.get(key, 0) + 1
        for drug in event["drugs"] or [None]:
            events.append(
                {
                    "text_id": text_id,
                    "event": event["name"],
                    "assertion": event["assertion"],
                    "drug": drug,
                    "start_offset": start,
                    "end_offset": end,
                }
            )
    return drugs, events


def generate() -> dict:
    rng = random.Random(SEED)
    assert sum(MIX.values()) == N_TEXTS
    kinds = [kind for kind, count in MIX.items() for _ in range(count)]
    rng.shuffle(kinds)
    no_drug_texts = list(NO_ADE_NO_DRUG)
    rng.shuffle(no_drug_texts)

    reports, drug_mentions, event_mentions = [], [], []
    answers: dict[str, str] = {}
    for index, kind in enumerate(kinds):
        for _attempt in range(200):
            spec = _make_text(rng, kind, no_drug_texts)
            if spec["text"] not in answers:
                break
        else:
            message = f"Could not make a new {kind} text"
            raise RuntimeError(message)
        text_id = f"text-{index + 1:04d}"
        reports.append({"text_id": text_id, "text": spec["text"]})
        drugs, events = _rows(text_id, spec)
        drug_mentions += drugs
        event_mentions += events
        answers[spec["text"]] = json.dumps(spec["answer"])
    return {
        "reports": reports,
        "drug_mentions": drug_mentions,
        "event_mentions": event_mentions,
        "answers": {"extract": answers},
    }


def main() -> None:
    data = generate()
    tables = {
        "reports": pa.Table.from_pylist(data["reports"], schema=REPORTS),
        "drug_mentions": pa.Table.from_pylist(data["drug_mentions"], schema=DRUG_MENTIONS),
        "event_mentions": pa.Table.from_pylist(data["event_mentions"], schema=EVENT_MENTIONS),
    }
    spec = REGISTRY["build_knowledge_graph"]
    tables.update(call_run(spec, tables, spec.params_cls(), None))
    sample_dir = REPO / "data" / "sample"
    for name, table in tables.items():
        pq.write_table(table, sample_dir / f"{name}.parquet")
        print(f"{name}: {table.num_rows} rows")
    answers_path = REPO / "tests" / "recorded_answers.json"
    answers_path.write_text(json.dumps(data["answers"], indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

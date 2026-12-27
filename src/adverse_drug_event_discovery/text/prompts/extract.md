task: extract

Read one conversational text, for example a forum post or a call note. Name the drugs in it and the
adverse events: harmful reactions or symptoms the text mentions, asks about or denies. Answer with
one JSON object that follows the schema, and no prose.

- `drugs`: every drug the text names, each as `{"name": ...}`, written as in the text.
- `events`: one entry for each adverse-event mention, with:
  - `name`: the event, written as in the text.
  - `assertion`, one of:
    - `experienced`: it happened, to the writer or to another person. This says only that it
      happened; whether a drug is tied to it, `drugs` alone says.
    - `experienced_drug_unsure`: it happened, and the drug it is tied to is only suspected: the
      writer is not sure, wonders, or cannot tell which of two drugs it was.
    - `unclear_if_happened`: the text is not sure that it happened at all.
    - `feared_or_asked`: it is feared, asked about, or read about.
    - `conditional`: it would happen only under a condition.
    - `denied`: the text says it did not happen.
  - `drugs`: the names of the drugs the text ties to this mention. Give several when the text cannot
    tell them apart. Give none when it ties it to no drug, or says the drug is not the cause. For a
    denied event, give the drug the denial is about: "the warfarin has not caused hair loss" denies
    hair loss for warfarin.

For example, "The sunburn is not from the Xanax, that was the beach" gives the drug Xanax and the
event sunburn with `"assertion": "experienced"` and `"drugs": []`.

Never tie an event to a drug only because both are in the text. A text with no drug and no event
gives `{"drugs": [], "events": []}`.

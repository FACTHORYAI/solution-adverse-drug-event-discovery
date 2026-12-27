task: extract

Read one conversational text, for example a forum post or a call note. Name the drugs in it and the
adverse events: harmful reactions or symptoms the text connects, or asks whether to connect, with a
drug. Answer with one JSON object that follows the schema, and no prose.

- `drugs`: every drug the text names, each as `{"name": ...}`, written as in the text.
- `events`: one entry for each adverse-event mention, with:
  - `name`: the event, written as in the text.
  - `assertion`, one of:
    - `present`: the writer has or had it.
    - `someone_else`: another person has or had it.
    - `possible`: the writer only suspects it, or is not sure that the drug caused it.
    - `hypothetical`: it is feared, asked about, or read about.
    - `conditional`: it would happen only under a condition.
    - `absent`: the text says it did not happen.
  - `drugs`: the names of the drugs the text ties to this mention. Give several when the text cannot
    tell them apart, and none when it ties it to no drug. A drug the text says is not the cause is
    not listed.

A text with no drug and no event gives `{"drugs": [], "events": []}`.

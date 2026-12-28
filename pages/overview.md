# Adverse Drug Event Discovery

This solution reads short texts about medicines, such as forum posts and call notes, and shows which drugs and adverse events are reported together more often than expected.

## What it answers

Is an adverse event reported with a drug more often than with all other drugs? And did someone experience the event, or was it only feared, unclear or denied? The app lists each drug and event with its reporting odds ratio (ROR), shows the four counts behind it, and shows texts with the drug and the event marked.

## How the ratio is counted

- A pair is counted once for each text that ties its drug to its event. A text that ties two pairs counts once for each. A text that names a drug and an event without tying them counts nothing for that pair.
- Experienced events count, whether the writer or another person had them. An event that happened while the drug is only suspected counts too, unless you leave it out. Unclear, feared, asked-about and conditional events count only when you choose them. Denied events never count.
- For a drug and an event, the counted pairs are divided into four: this pair (a), this drug with another event (b), this event with another drug (c), and all other pairs (d). Each drug's counts are so compared with those of all other drugs.
- The ROR is (a × d) divided by (b × c). 1 means no difference.
- Its 95 % confidence interval is computed on the logarithm of the ratio. It is the range of ratios the counts allow. “Above expected” means that the whole interval is above 1.
- Where one of the four counts is 0, 0.5 is added to each, and the table marks the pair with “Zero cell”. Such a ratio is unstable.
- A pair tied by fewer texts than the minimum, 3 by default, has no ratio.
- The interval takes the counted pairs as independent; where one text ties several, it is somewhat too narrow. Many pairs are tested at once, so some stand above expected by chance.
- The method is described in Rothman, Lanes and Sacks, Pharmacoepidemiology and Drug Safety 13 (2004), 519–523.

## What it runs on

It reads the texts, and the drugs and events taken from them beforehand, each with its place in the text. The sample texts are invented. The pairs that stand out in them were put there on purpose, so they say nothing about any medicine.

## Using your own data

The app reads three tables. Load them in the data catalog from a file, or use a source your administrator connected, then choose them under **Data** on the app's page.

- **Texts:** one row per text, with an id and the text.
- **Events:** one row per event a text mentions and drug it ties the event to, with the id of the text, the place in it, and how the event is reported: experienced, experienced with the drug only suspected, unclear, feared or asked about, under a condition, or denied.
- **Drugs:** one row per place a text names a drug, with the id of the text.

A text-extraction step your organisation runs reads the events and drugs out of the texts. This app does not do that itself. A missing column, or a value that cannot be read, stops the app before it runs, and it says which column. If your columns are named differently, ask the agent to run the app on your tables: it proposes which column is which, and you accept that before anything runs.

## Limits

- That a drug and an event are reported together is no proof that the drug caused the event.
- A ratio from reports says nothing about how often an event happens among people who take a drug.
- Names are compared as written, ignoring letter case, extra spaces and the kind of dash. A brand name and its generic name are counted apart, as are two words for the same event.
- The results depend on how well the drugs, events and ties were read from the texts.
- The results are for research and analysis, not for clinical decisions.

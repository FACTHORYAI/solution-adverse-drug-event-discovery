# Adverse Drug Event Discovery

This solution reads short texts about medicines, such as forum posts and call notes, and shows which drugs and adverse events are reported together more often than expected.

## What it answers

Is a drug reported together with a side effect more often than the other drugs are? And did someone experience the event, or was it only feared, suspected or denied? The app lists each drug and event with its reporting odds ratio, shows the four counts behind it, and shows the texts with the drug and the event marked.

## How the ratio is counted

- One report is one text. A text counts when it ties a drug to an event of a kind you chose.
- By default these are events the writer had and events another person had. Suspected, feared, asked about, conditional and denied events do not count until you choose them.
- For a drug and an event, the reports are divided into four: with both, with the drug only, with the event only, and with neither. The reporting odds ratio is (both × neither) divided by (drug only × event only).
- The 95 % interval is computed on the logarithm of the ratio. Where one of the four counts is 0, 0.5 is added to each.
- A pair with fewer reports than the minimum, 3 by default, has no ratio.
- The method is described in Rothman, Lanes and Sacks, Pharmacoepidemiology and Drug Safety 13 (2004), 519–523.

## What it runs on

It reads the texts, and the drugs and events taken from them beforehand, each with its place in the text. The sample texts are invented. The pairs that stand out in them were put there on purpose, so they say nothing about any medicine.

## Limits

- A drug and an event reported together is no proof that the drug caused the event.
- A ratio from reports says nothing about how often an event happens among people who take a drug.
- Names are compared as written, ignoring letter case and extra spaces. A brand name and its generic name are counted apart, as are two words for the same event.
- The results depend on how well the drugs, events and kinds were read from the texts.
- The results are for research and analysis, not for clinical decisions.

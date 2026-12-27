# Adverse Drug Event Discovery

This solution reads short texts about medicines, such as forum posts and call notes, and shows which drugs and adverse events are reported together more often than expected.

## What it answers

Is an adverse event reported with a drug more often than with the other drugs in the same texts? And did someone experience the event, or was it only feared, unclear or denied? The app lists each drug and event with its reporting odds ratio (ROR), shows the four counts behind it, and shows texts with the drug and the event marked.

## How the ratio is counted

- One report is one text. A drug and an event count together only where the text ties this drug to this event. Two people in one text, each with a drug and an event, are not crossed. An event the text ties to no drug counts nowhere.
- Experienced events count, whether the writer or another person had them. An event that happened while the drug is only suspected counts too, unless you leave it out. Unclear, feared, asked-about and conditional events count only when you choose them. Denied events never count.
- The reports are the texts with at least one such tie. For a drug and an event they are divided into four: those that tie the two (a), the others with this drug (b), those with this event and without this drug (c), and the rest (d).
- The ROR is (a × d) divided by (b × c). 1 means no difference.
- Its 95 % confidence interval is computed on the logarithm of the ratio. “Above expected” means that the whole interval is above 1.
- Where one of the four counts is 0, 0.5 is added to each, and the table marks the pair with “Zero cell”. Such a ratio is unstable.
- A pair with fewer reports than the minimum, 3 by default, has no ratio.
- Many pairs are tested at once, so some stand above expected by chance.
- The method is described in Rothman, Lanes and Sacks, Pharmacoepidemiology and Drug Safety 13 (2004), 519–523.

## What it runs on

It reads the texts, and the drugs and events taken from them beforehand, each with its place in the text. The sample texts are invented. The pairs that stand out in them were put there on purpose, so they say nothing about any medicine.

## Limits

- That a drug and an event are reported together is no proof that the drug caused the event.
- A ratio from reports says nothing about how often an event happens among people who take a drug.
- Names are compared as written, ignoring letter case, extra spaces and the kind of dash. A brand name and its generic name are counted apart, as are two words for the same event.
- The results depend on how well the drugs, events and ties were read from the texts.
- The results are for research and analysis, not for clinical decisions.

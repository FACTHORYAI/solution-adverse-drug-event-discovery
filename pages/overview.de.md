# Unerwünschte Arzneimittelereignisse

Diese Lösung liest kurze Texte über Arzneimittel, etwa Forenbeiträge und Anrufnotizen, und zeigt, welche Arzneimittel und unerwünschten Ereignisse häufiger gemeinsam berichtet werden als erwartet.

## Was sie beantwortet

Wird ein Arzneimittel häufiger zusammen mit einer Nebenwirkung berichtet als die anderen Arzneimittel? Und hat jemand das Ereignis erlebt, oder wurde es nur befürchtet, vermutet oder verneint? Die App listet jedes Arzneimittel und Ereignis mit seiner Reporting Odds Ratio, zeigt die vier Zahlen dahinter und zeigt die Texte mit markiertem Arzneimittel und Ereignis.

## Wie die Kennzahl gezählt wird

- Eine Meldung ist ein Text. Ein Text zählt, wenn er ein Arzneimittel mit einem Ereignis einer von Ihnen gewählten Art verbindet.
- Voreingestellt sind Ereignisse, die die schreibende Person selbst oder eine andere Person erlebt hat. Vermutete, befürchtete, erfragte, bedingte und verneinte Ereignisse zählen erst, wenn Sie sie wählen.
- Für ein Arzneimittel und ein Ereignis werden die Meldungen in vier Gruppen geteilt: mit beiden, nur mit dem Arzneimittel, nur mit dem Ereignis und mit keinem. Die Reporting Odds Ratio ist (beide × keines) geteilt durch (nur Arzneimittel × nur Ereignis).
- Das 95-%-Intervall wird auf dem Logarithmus der Kennzahl berechnet. Ist eine der vier Zahlen 0, wird zu jeder 0,5 addiert.
- Ein Paar mit weniger Meldungen als der Mindestzahl, voreingestellt 3, bekommt keine Kennzahl.
- Das Verfahren ist beschrieben bei Rothman, Lanes und Sacks, Pharmacoepidemiology and Drug Safety 13 (2004), 519–523.

## Welche Daten sie liest

Sie liest die Texte und die vorher daraus gewonnenen Arzneimittel und Ereignisse, jeweils mit ihrer Stelle im Text. Die Beispieltexte sind erfunden. Die Paare, die darin auffallen, wurden absichtlich hineingelegt und sagen nichts über ein Arzneimittel aus.

## Grenzen

- Werden Arzneimittel und Ereignis gemeinsam berichtet, ist das kein Beweis, dass das Arzneimittel das Ereignis verursacht hat.
- Eine Kennzahl aus Meldungen sagt nichts darüber, wie oft ein Ereignis bei Menschen auftritt, die ein Arzneimittel nehmen.
- Namen werden so verglichen, wie sie geschrieben sind, ohne Rücksicht auf Groß- und Kleinschreibung und überzählige Leerzeichen. Handelsname und Wirkstoffname werden getrennt gezählt, ebenso zwei Wörter für dasselbe Ereignis.
- Die Ergebnisse hängen davon ab, wie gut Arzneimittel, Ereignisse und Arten aus den Texten gelesen wurden.
- Die Ergebnisse dienen der Forschung und der Auswertung, nicht klinischen Entscheidungen.

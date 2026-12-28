# Unerwünschte Arzneimittelereignisse

Diese Lösung liest kurze Texte über Arzneimittel, etwa Forenbeiträge und Anrufnotizen, und zeigt, welche Arzneimittel und unerwünschten Ereignisse häufiger gemeinsam berichtet werden als erwartet.

## Was sie beantwortet

Wird ein unerwünschtes Ereignis bei einem Arzneimittel häufiger berichtet als bei allen anderen Arzneimitteln? Und hat jemand das Ereignis erlebt, oder wurde es nur befürchtet, ist es unklar, oder wurde es verneint? Die App listet jedes Arzneimittel und Ereignis mit seiner Reporting Odds Ratio (ROR), zeigt die vier Zahlen dahinter und zeigt Texte mit markiertem Arzneimittel und Ereignis.

## Wie die ROR gezählt wird

- Ein Paar wird je Text, der sein Arzneimittel mit seinem Ereignis verbindet, einmal gezählt. Ein Text, der zwei Paare verbindet, zählt für jedes einmal. Ein Text, der Arzneimittel und Ereignis nennt, ohne sie zu verbinden, zählt für dieses Paar nichts.
- Erlebte Ereignisse zählen, ob die schreibende oder eine andere Person sie erlebt hat. Auch ein eingetretenes Ereignis, bei dem das Arzneimittel nur vermutet wird, zählt, solange Sie es nicht abwählen. Unklare, befürchtete, erfragte und bedingte Ereignisse zählen erst, wenn Sie sie wählen. Verneinte Ereignisse zählen nie.
- Für ein Arzneimittel und ein Ereignis werden die gezählten Paare in vier Gruppen geteilt: dieses Paar (a), dieses Arzneimittel mit einem anderen Ereignis (b), dieses Ereignis mit einem anderen Arzneimittel (c) und alle übrigen Paare (d). So werden die Zahlen eines Arzneimittels mit denen aller anderen Arzneimittel verglichen.
- Die ROR ist (a × d) geteilt durch (b × c). 1 bedeutet kein Unterschied.
- Ihr 95-%-Konfidenzintervall wird auf dem Logarithmus der ROR berechnet. Es ist der Bereich der Werte, die zu den Zahlen passen. „Über Erwartung“ heißt, dass das ganze Intervall über 1 liegt.
- Ist eine der vier Zahlen 0, wird zu jeder 0,5 addiert, und die Tabelle markiert das Paar mit „Nullzelle“. Eine solche ROR ist unsicher.
- Ein Paar, das weniger Texte verbinden als die Mindestzahl, voreingestellt 3, bekommt keine ROR.
- Das Intervall nimmt die gezählten Paare als unabhängig an; wo ein Text mehrere verbindet, ist es etwas zu eng. Es werden viele Paare zugleich geprüft, einige liegen daher zufällig über Erwartung.
- Das Verfahren ist beschrieben bei Rothman, Lanes und Sacks, Pharmacoepidemiology and Drug Safety 13 (2004), 519–523.

## Welche Daten sie liest

Sie liest die Texte und die vorher daraus gewonnenen Arzneimittel und Ereignisse, jeweils mit ihrer Stelle im Text. Die Beispieltexte sind erfunden. Die Paare, die darin auffallen, wurden absichtlich hineingelegt und sagen nichts über ein Arzneimittel aus.

## Mit eigenen Daten

Die App liest drei Tabellen. Laden Sie sie im Datenkatalog aus einer Datei oder verwenden Sie eine Quelle, die Ihr Administrator angebunden hat, und wählen Sie sie dann auf der Seite der App unter **Daten**.

- **Texte:** eine Zeile je Text, mit einer Kennung und dem Text.
- **Ereignisse:** eine Zeile je Ereignis, das ein Text nennt, und Arzneimittel, mit dem er es verbindet, mit der Kennung des Textes, der Stelle darin und der Art, wie das Ereignis berichtet wird: erlebt, erlebt mit nur vermutetem Arzneimittel, unklar, befürchtet oder erfragt, nur unter einer Bedingung oder verneint.
- **Arzneimittel:** eine Zeile je Stelle, an der ein Text ein Arzneimittel nennt, mit der Kennung des Textes.

Ereignisse und Arzneimittel liest ein Schritt zur Textauswertung, den Ihre Organisation betreibt, aus den Texten. Diese App liest sie nicht selbst heraus. Fehlt eine Spalte oder lässt sich ein Wert nicht lesen, hält die App vor der Ausführung an und nennt die Spalte. Heißen Ihre Spalten anders, bitten Sie den Agenten, die App auf Ihren Tabellen auszuführen: Er schlägt vor, welche Spalte welche ist, und Sie bestätigen das, bevor etwas läuft.

## Grenzen

- Werden Arzneimittel und Ereignis gemeinsam berichtet, ist das kein Beweis für einen ursächlichen Zusammenhang.
- Eine ROR aus Meldungen sagt nichts darüber, wie oft ein Ereignis bei Menschen auftritt, die ein Arzneimittel nehmen.
- Namen werden so verglichen, wie sie geschrieben sind, ohne Rücksicht auf Groß- und Kleinschreibung, überzählige Leerzeichen und die Art des Bindestrichs. Handelsname und Wirkstoffname werden getrennt gezählt, ebenso zwei Wörter für dasselbe Ereignis.
- Die Ergebnisse hängen davon ab, wie gut Arzneimittel, Ereignisse und ihre Verbindungen aus den Texten gelesen wurden.
- Die Ergebnisse dienen der Forschung und der Auswertung, nicht klinischen Entscheidungen.

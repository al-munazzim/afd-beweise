# Lokale Zitatsuche: Betrieb und Übergabe

```mermaid
flowchart LR
  OCR[Lokale Seitentexte] --> B[Textblöcke ohne Datenbank]
  B --> H[Benchmark gegen verdeckte Fundstellen]
  B --> R[Abgleich gegen gesamten Bestand]
  R --> K[Private Rangliste]
  K --> C[Begrenzte Prüfausschnitte]
  W[Lokale WebP-Seiten] --> C
  W --> T[Bildstreifen und zweite OCR]
  T --> P[Separate private Hinweise]
```

**Stopp nach der Vorbereitung.** Kein Modellaufruf, kein Aufruf gedruckter Links, keine Änderung an `data/`, SQLite oder Prüfstatus. Die Suche prüft nicht, ob die zitierten Quellen richtig sind. Sie ersetzt weder die Bildprüfung noch eine vollständige Seitensichtung. Alle Ergebnisse unter `local/discovery/` sind privat; keine OCR, Ausschnitte oder Rohvorschläge committen. Auch `report.json` ist kein Freigabeprotokoll.

## Wiederholen

Vom Repo-Wurzelverzeichnis aus, Python 3.11. Für die Installation einmalig Paketquellen oder lokalen Cache verwenden. Danach läuft die Suche offline.

```bash
uv venv --python 3.11 .venv  # nur bei fehlender Umgebung
uv pip install --python .venv/bin/python -r requirements.txt
make test
WORK="$HOME/downloads/afd-gutachten-2026"  # ggf. anpassen
# Schneller Textlauf; keine Bilddateien oder Tesseract nötig
.venv/bin/python -m scripts.benchmark_discovery --work "$WORK" --run text-02 --retry 0 --crops 0
# Vollständige lokale Pipeline mit zwei begrenzten Zusatzschritten
tesseract --version
.venv/bin/python -m scripts.benchmark_discovery --work "$WORK" --run local-02 --holdout 100 --retry 12 --crops 10
```

- `$WORK/ocr/pages/page-001.txt` bis `page-682.txt` müssen UTF-8 und nicht leer sein. Für den Bildlauf auch `$WORK/pages/page-NNN.webp`, `tesseract` im PATH und `$WORK/ocr/tessdata/{deu,eng}.traineddata` bereitstellen. Die WebPs werden beim Lesen gegen `data/pages.json` geprüft. Textdateien stammen aus einem separaten OCR-Lauf; ihr Fingerabdruck bestätigt keine Bildzuordnung.
- Falls nur die OCR fehlt: `.venv/bin/python -m scripts.ocr_report --images "$WORK/pages" --output "$WORK/ocr" --tessdata "$WORK/ocr/tessdata" --workers 2`. Bestehende Texte werden wiederverwendet. Bei geänderten Bildern oder OCR-Einstellungen einen frischen Bestand verwenden. Kein `make all` nötig.
- Jeder Lauf benötigt einen frischen Namen. Fehlende Inputs, abweichende Bildhashes oder Tesseract-Fehler abbrechen lassen. Nur Ordner **mit abschließendem `report.json`** verwenden. Bei Abbruch neuen Namen wählen; keine Ergebnisse verschiedener Läufe zusammenkopieren. Für Vergleiche Commit, Parameter, Versionen und die beiden SHA-256-Werte aus dem Bericht sichern.

## Wie die Auswahl entsteht

1. `scripts/discover_quotes.py` entfernt typische Kopf- und Fußzeilen und verbindet die Texte in Seitenfolge. Es erkennt gepaarte Anführungszeichen über bis zu drei Seiten und ergänzend Absätze ab 40 Zeichen mit Einleitung oder nachfolgendem Quellenhinweis. Keine Belegnummer erforderlich. Abgrenzung anhand von Leerzeilen und Interpunktion, **nicht** anhand verlässlicher Einrückungen. Verschachtelte, fehlende oder falsch erkannte Anführungszeichen, Querbezüge und Seitenwechsel können Blöcke verschieben oder zerlegen. Die nächste Nummer im nachfolgenden Text ist nur ein Suchhinweis. IDs hängen von Text und Position ab, nicht dauerhaft als Fundstellen-IDs verwenden.
2. `scripts/match_existing_evidence.py` normalisiert Großschreibung, Leer- und Sonderzeichen und vergleicht den Wortlaut mit RapidFuzz. `matches` enthält je Treffer `[ID, Ähnlichkeit, Seitenüberschneidung, gleicher Beleg auf derselben Seite]`. Ab 85 gilt ein Text als ähnlich, unter 14 Zeichen nur bei 100. Auch exakte Teiltexte ab 30 Zeichen in beiden Richtungen werden markiert. `likely_known` verlangt einen einzigen Treffer mit mindestens 94, mindestens 14 Zeichen, Seitenüberschneidung und passendem Beleg. Andere Treffer sind `overlap`, der Rest `review`. Alle bleiben in `blocks.json`: gleicher Text und Beleg beweisen keine identische Person, Sammlung oder Quelle.
3. Punkte: +30 Blockanfang, +25 folgender Quellenhinweis, +15 Einleitung, +10 paarige Anführungszeichen, +10 ab 60 normalisierten Zeichen. Dazu +20 für `review`, 0 für `overlap`, −40 für `likely_known`. Sortierung absteigend, dann nach Seite und ID. `shortlist.json` ab 95 Punkten ist ein Arbeitsfilter, keine Wahrscheinlichkeit. Insbesondere kurze Zitate und Kandidaten mit Textüberlappung fallen leicht heraus. Für Stichproben auch die niedrigeren Ränge heranziehen.
4. `scripts/extract_quote_crops.py` nutzt Pillow statt einer weiteren OpenCV-Abhängigkeit. Dunkle, zusammenhängende Bildstreifen werden nach Höhe relativ zur Textmenge der Seite priorisiert. Die ersten `--retry` Streifen werden mit Kontrastanpassung und zweifacher Vergrößerung neu gelesen (Tesseract PSM 11). `regions.json` ist eine **separate** Warteschlange: mindestens drei abweichende 18-Zeichen-Stücke zählen als `novel_bands`, auch OCR-Rauschen kann das auslösen. Keine automatische Addition zur Textliste. Diese Heuristik übersieht insbesondere helle Screenshots und erkennt auch normalen Satzspiegel.
5. Für die ersten `--crops` Textkandidaten lokalisiert Tesseract PSM 3 den Text über Wortkoordinaten. PNGs enthalten die volle Breite, 200 Pixel davor und 260 danach. Bei mehrseitigen Blöcken, einer separaten Quellenseite oder unsicherer Position wird die ganze betreffende Seite ausgegeben. `crops.json` ordnet ID, Seite, Dateiname und Pixelrechteck zu. Ein Ausschnitt kann Kontext oder Quellenangabe abschneiden. Fehlenden Kontext immer am Seitenbild nachholen.

## Benchmark und tatsächlich gemessene Grenzen

`scripts/benchmark_discovery.py` sortiert die IDs nach SHA-256 von `blind-v1:` + ID. Die ersten 100 fehlen beim Abgleich für den Benchmark. Erst danach wird gegen diese 100 ausgewertet: mindestens eine gemeinsame Referenzseite und mindestens 90 Textähnlichkeit (unter 14 Zeichen exakt). Eine eindeutige Zuordnung maximiert die Anzahl wiedergefundener Referenzen. Bei konkurrierenden Treffern kann ein zuvor belegter Block neu zugeordnet werden. Die Suche bevorzugt höhere Ähnlichkeit, dann frühere Ränge, optimiert aber nicht gesondert die Trefferzahl innerhalb der ersten 100. `holdout.json` enthält die Einzelresultate. Das prüft Textwiedererkennung, **nicht** korrekte Sprecher, Belege oder Präzision bei neuen Zitaten. Gleiche Quellen können mehrere IDs haben. Die separate reale Rangliste verwendet wieder alle 831 Einträge.

Referenzlauf `local-v2` am 19.12.2026 auf Datenstand `5d3d8ed`, Tesseract 5.5.0, Parameter wie oben, rund 102 Sekunden. [Aggregierter Bericht ohne OCR](local-discovery-report.json). Der Textlauf lieferte bytegleiche Block-, Auswahl- und Benchmarkdateien. Der Schwellenwert wurde nach dem ersten Versuch von 85 auf 95 erhöht und Teiltextabgleich ergänzt; die wiederverwendete Stichprobe ist kein unabhängiger Abschlusstest.

- 682 Seiten, 4.359 Blöcke: 611 vermutlich bekannt, 542 Überschneidungen, 3.206 ohne starken Treffer. 282 priorisierte Blöcke auf 237 Seiten. **Keine Schätzung der Anzahl neuer Fundstellen.**
- 89/100 wiedergefunden, davon alle 89 außerhalb `likely_known`, 63 über der Auswahlgrenze, 19 unter den ersten 100 und 3 unter den ersten 10 im Benchmark. `queue_hits` zählt alle nicht als vermutlich bekannt einsortierten Treffer, nicht nur die engere Auswahl.
- Kurz: 14/16 erkannt, aber nur 1 in der Auswahl. Lang: 75/84 erkannt, 62 in der Auswahl. Mehrere Seitenverweise: 16/18 erkannt, 6 in der Auswahl (kein Beweis für einen Seitenumbruch). Ohne Belegnummer: 7/7 erkannt, 5 in der Auswahl. Gruppen überschneiden sich.
- `screens.json`: separater Test mit allen acht durch Notizen oder `filing_screenshot` erkennbaren Fällen, fünf erkannt, zwei in der Auswahl. Kein vollständiges Screenshot-Inventar. 930 Bildstreifen, 12 erneut gelesen, alle 12 mit abweichenden Textstücken. Die Zusatz-OCR geht nicht in die Wiederfindungsrate ein.

## Kurzitat-Pilot nach dem Referenzlauf

Wiederholen mit `.venv/bin/python -m scripts.benchmark_discovery --work ~/downloads/afd-gutachten-2026 --run short-repeat --offset 100 --retry 0 --crops 10`. Offset 100 überspringt die ersten 100 IDs in derselben Hash-Reihenfolge. Zum Vergleich `benchmark(..., selected=ordered[100:200])` auf Basis `be86c5f` mit denselben Eingaben verwenden. Der obige Bericht beschreibt den alten Stand.

Eigenständige Zitate unter 60 normalisierten Zeichen mit unmittelbar folgender Quellenmarke erhalten im Bereich `review` 30 Zusatzpunkte. Bei weniger als 30 Zeichen gilt ein enthaltener Wortlaut auf derselben Seite als Überschneidung, nicht automatisch als Dublette. Vergleich auf denselben 100 anderen Einträgen: 94 erkannt in beiden Varianten, Vorauswahl 68 → 72, erste 100 Ränge 19 → 23. Unter 15 kurzen Zitaten: 14 erkannt, davon 1 → 5 in der Vorauswahl und ebenso unter den ersten 100. Mit vollständigem Bestand: 293 Vorschläge auf 245 Seiten, davon 13 mit Bonus.

Bildpilot `short01`: Die ersten zehn Vorschläge waren alle aus der Bonusgruppe. Sieben bislang nicht als Zitat erfasste Passagen, zwei gesonderte Grafiktexte unter bekannten Belegen, ein bereits erfasster Videoauszug. Kein Zufallsstichprobenergebnis; nicht auf die übrigen 283 hochrechnen. Private Zuordnung: `local/reviews/short01.json`. Vor Übernahme Grafiktexte getrennt erfassen, bei Wiederholung nur den weiteren Beleg verknüpfen. Keine Freigabe und keine externe Quellenprüfung im Pilot.

## Freigabe und zweite Stichprobe

[Zuordnung des Piloten](../data/short_pilot.json): 9 neue Fundstellen und ein weiterer Seitenverweis auf eine bestehende Fundstelle. Zwei Grafiktexte teilen bereits indexierte Belege. Acht Rohanker wurden mit ursprünglicher ID nachgetragen, sieben davon waren bereits in älteren privaten Prüfentwürfen vorhanden. Neu im öffentlichen Bestand bedeutet nicht zwingend erstmals entdeckt.

Für die zweite Sichtung die Rangfolge **vor** der Freigabe festhalten: gleicher Code und gleiche OCR wie beim Kurzitat-Pilot, `data/evidence.json` aus `be86c5f`, `--offset 100 --crops 40 --retry 0`, Ränge 11–40 einschließlich. Bildausschnitte und erforderliche Seitenwechsel prüfen, mit 840 Fundstellen abgleichen. Nur Sichtung, keine Übernahme aus dieser Gruppe: 20 aussichtsreiche Kandidaten, 4 Zuordnungsprobleme, 6 außerhalb des Ziels (eingebettete Begriffe, Gerichtstext, Literaturtitel). Private Entscheidungen: `local/reviews/short02.json`. Vor Freigabe Wortlaut und Sprecher im Detail übertragen, insbesondere bei Weiterverbreitungen. Mit der eingefrorenen Liste bleiben 253 weitere Blöcke; beim erneuten Ranking IDs statt Rangnummern abgleichen. Keine Hochrechnung und keine Prüfung externer Quellen.

## Freigabe nach der zweiten Sichtung und Block 41–70

Basis: `46d0ee6`, Rangfolge aus `short01` wie oben. [Freigabeprotokoll](../data/discovery_release.json) mit Rang, Fundstellen-ID und vorhandenen OCR-IDs. Die 20 zurückgelegten Kandidaten aus der zweiten Sichtung lieferten 21 Einträge (Bildtext und Kommentar getrennt). Die folgenden 30 Ränge lieferten 22 weitere Einträge; ein Abdruck war bereits erfasst, sieben Treffer waren Titel oder Gerichtstext. Die vier unklaren Zuordnungen aus der zweiten Sichtung bleiben separat zurückgestellt.

43 neue Fundstellen, davon 17 ohne Belegnummer. 23 bisher nicht indexierte Rohanker wurden nachgetragen; Beleg 394b auf S. 303 hat keinen Rohanker. In der Belegzeile 426 auf S. 121 steht ein anderes Datum als in der Einleitung; die Anmerkung nennt beide. Die Originalquellen wurden nicht geprüft. Keine Vollseitenfreigabe.

### Block 71–100

16 Fundstellen aus 15 Rängen (Fotoaufschrift und Begleittext bei Rang 91 getrennt), sechs nachgetragene OCR-Anker. Fünf Treffer bereits abgedeckt, sechs ohne eigenständiges Zitat. Bei Rang 77 zählt der gedruckte Beleg 33; der verworfene OCR-Treffer 2 bleibt unverändert. Nur der Schriftsatz wurde geprüft.

Vier Fälle zurückgestellt: Für 71 und 86 fehlt ein Nachweistyp für Verwaltungsvorgänge. Bei 75 vor einer Zusammenführung S. 199–200 gegen S. 355 abgleichen (überlappender Redebeitrag). Bei 78 widersprechen sich die Quellenangaben; der bestehende offene Hinweis bleibt bestehen. Das Freigabeprotokoll zählt kumulativ seit `46d0ee6`.

### Block 101–130

25 neue Fundstellen aus 30 Vorschlägen, fünf ohne eigenständige relevante Äußerung, keine weiteren Rückstellungen. Acht OCR-Anker nachgetragen. Eingebettete Teilzitate auf S. 301 und 303–304 wurden nicht separat gezählt. Auf S. 295 weichen Einleitung und Protokollzeile voneinander ab; das Rededatum bleibt offen. Prüfung nur am Schriftsatz, nicht an den Originalquellen.

### Block 131–160

25 neue Fundstellen, davon 14 ohne Belegnummer; elf OCR-Anker nachgetragen. Die übrigen fünf Treffer sind Artikeltitel. Auf S. 333 kam nur der erste der beiden Höchst-Blöcke hinzu. Auf S. 360 bleibt `357*` der bereits erfassten Grafik zugeordnet. Auf S. 377 stehen vier eigenständige Zitate. Keine neuen Rückstellungen, keine Prüfung der Originalquellen.

### Block 161–190

21 neue Fundstellen, davon acht ohne Belegnummer; zwölf OCR-Anker nachgetragen. Sieben Treffer ohne eigenes Zitat und ein bereits erfasster Quellentitel. Rang 161 bleibt zurückgestellt: Auf S. 399 lässt sich Beleg 198 wegen widersprüchlicher Quellenangaben nicht eindeutig zuordnen. Teilzitate auf S. 441–442 wurden nicht doppelt gezählt. Keine externe Quellenprüfung.

### Block 191–220

23 neue Fundstellen, davon 17 ohne Belegnummer; sechs OCR-Anker nachgetragen. Sechs Treffer waren reine Quellenzeilen. Rang 210 bleibt zurückgestellt: Auf S. 507 steht Beleg 165 zweimal. Der einzige OCR-Anker gehört zur Sammelzeile, nicht zur Einzelzeile unter dem Zitat. Vor einer Freigabe müssen beide Vorkommen getrennt abbildbar sein. Keine externe Quellenprüfung.

### Block 221–250

26 neue Fundstellen, davon zehn ohne Belegnummer; 16 OCR-Anker nachgetragen. Zwei Überschriften wurden ausgeschlossen. Rang 246 enthält einen bereits auf S. 359 erfassten Redeschluss; die abweichende Anrede vor der Auslassung ist bei einem späteren Abgleich der Abdrucke zu beachten. Rang 244 bleibt zurückgestellt: Für die unnummerierte Materialsammlung fehlt ein passender Nachweistyp. Keine externe Quellenprüfung.

### Block 251–280

20 neue Fundstellen, davon neun ohne Belegnummer; elf OCR-Anker nachgetragen. Vier Treffer waren bereits erfasst, vier lieferten kein eigenständiges Zitat. Zwei Zuordnungen bleiben offen: Auf S. 590 stimmen bei Beleg 621 die Plattformangaben nicht überein (Facebook/Telegram); auf S. 603–604 weicht der Vorname bei Beleg 602 ab (Udo/Uwe Stein). Keine externe Quellenprüfung.

### Abschluss der Rangliste (281–293)

Drei neue Fundstellen aus zwei Rängen: zwei getrennte Passagen zu Beleg 309 und eine zu Beleg 332. Elf Vorschläge lieferten kein eigenständiges Zitat. Bei Rang 290 gehören die beiden in indirekte Rede eingebetteten Fragmente auf S. 671 zu Beleg 347, nicht 348. Die Quellenzeile bleibt als geprüfter Verweis ohne eigenes Zitat erfasst.

Alle 293 Vorschläge der eingefrorenen Liste wurden am Schriftsatzbild gesichtet. Die Bilanz zählt jeden Rang einmal: 208 lieferten 211 neue Fundstellen, 13 waren bereits abgedeckt (darunter ein zusätzlicher Seitenverweis im Pilot), 59 lagen außerhalb des Suchziels und 13 bleiben zurückgestellt. Von 831 auf 1.042 Fundstellen: neun neue im [Pilot](../data/short_pilot.json), 202 im [Freigabeprotokoll](../data/discovery_release.json). Letzteres umfasst 273 Ränge: die 20 erneut geprüften Kandidaten aus der zweiten Sichtung und die Ränge 41–293. Die vier frühen Rückstellungen (18, 23, 34, 35) betreffen Beitragsgrenzen und Sprecherzuordnung und kommen zu den neun späteren hinzu.

Die Rangliste ist abgearbeitet, nicht das gesamte Dokument. Die 13 Rückstellungen sind keine zusätzliche Kategorie im OCR-Register. Die Originalquellen wurden nicht unabhängig geprüft.

## Historische Budgetplanung vor dem Kurzitat-Pilot

Der Referenzlauf liegt im Arbeitsverzeichnis `~/work/afd-beweise-discovery/local/discovery/local-v2/`. Zehn Kandidaten sind als elf Bilder vorbereitet, darunter eine Ganzseite. Kein Bild wurde für diesen Lauf an ein Sprachmodell übergeben. Zur Budgetplanung z. B. 800–2.500 Eingabe- und Ausgabetokens **pro Kandidat als Annahme**, nicht als Abrechnung: 8.000–25.000 für zehn, 225.600–705.000 für alle 282, ohne zusätzlichen Agentenkontext, Nachbarseiten oder Wiederholungen. Tatsächlicher Verbrauch hängt von Bildencoder, Auflösung und Antwortlänge ab. Vor Skalierung den realen Verbrauch und die Ausbeute eines kleinen Pakets messen.

1. Vor weiteren Kosten zuerst `holdout.json` auf verpasste Kurztexte und Seitenwechsel untersuchen, eine separate Kurztextauswahl entwickeln und an einer neuen, noch nicht zur Abstimmung verwendeten Gruppe testen. Keine pauschale Freigabe für Bildprüfung oder externe Recherche.
2. Falls beauftragt: erst mit aktuellen Fundstellen, `data/ocr_candidates.json`, `data/filing_recheck_271.json` und vorhandenen privaten Entscheidungen abgleichen. Auch ein Treffer ohne Textübereinstimmung kann schon geprüft sein. Neue IDs nicht aus der Reihenfolge ableiten.
3. Je Kandidat privat Laufname, Block-ID, tatsächlich gelesene Seiten, Ergebnis (`ready`, `already_covered`, `not_quote`, `hold`), Begründung und ggf. Ziel-ID protokollieren. Wortlaut, Anfang/Ende, Sammlung, gedruckte Belegnummer und Rollen am Bild prüfen. Hinweise nie automatisch publizieren. Für eine spätere Veröffentlichung gilt das [Prozessmodell](process-model.md); Originalquellen bleiben ungeprüft (`filing_only`).

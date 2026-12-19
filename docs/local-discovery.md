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

## Nächster Schritt – nur nach Entscheidung über das Budget

Der Referenzlauf liegt im Arbeitsverzeichnis `~/work/afd-beweise-discovery/local/discovery/local-v2/`. Zehn Kandidaten sind als elf Bilder vorbereitet, darunter eine Ganzseite. Kein Bild wurde für diesen Lauf an ein Sprachmodell übergeben. Zur Budgetplanung z. B. 800–2.500 Eingabe- und Ausgabetokens **pro Kandidat als Annahme**, nicht als Abrechnung: 8.000–25.000 für zehn, 225.600–705.000 für alle 282, ohne zusätzlichen Agentenkontext, Nachbarseiten oder Wiederholungen. Tatsächlicher Verbrauch hängt von Bildencoder, Auflösung und Antwortlänge ab. Vor Skalierung den realen Verbrauch und die Ausbeute eines kleinen Pakets messen.

1. Vor weiteren Kosten zuerst `holdout.json` auf verpasste Kurztexte und Seitenwechsel untersuchen, eine separate Kurztextauswahl entwickeln und an einer neuen, noch nicht zur Abstimmung verwendeten Gruppe testen. Keine pauschale Freigabe für Bildprüfung oder externe Recherche.
2. Falls beauftragt: erst mit aktuellen Fundstellen, `data/ocr_candidates.json`, `data/filing_recheck_271.json` und vorhandenen privaten Entscheidungen abgleichen. Auch ein Treffer ohne Textübereinstimmung kann schon geprüft sein. Neue IDs nicht aus der Reihenfolge ableiten.
3. Je Kandidat privat Laufname, Block-ID, tatsächlich gelesene Seiten, Ergebnis (`ready`, `already_covered`, `not_quote`, `hold`), Begründung und ggf. Ziel-ID protokollieren. Wortlaut, Anfang/Ende, Sammlung, gedruckte Belegnummer und Rollen am Bild prüfen. Hinweise nie automatisch publizieren. Für eine spätere Veröffentlichung gilt das [Prozessmodell](process-model.md); Originalquellen bleiben ungeprüft (`filing_only`).

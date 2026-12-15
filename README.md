# AfD-Beweise: nachvollziehbarer Quellenindex

Ein öffentliches, **vorläufiges** Arbeitsprojekt zur Klageerwiderung vom 4. Dezember 2026 im Verfahren vor dem VG Köln (13 K 3895/25). NIUS stellt [682 Seiten als Bilder](https://can-puvg-dfssae-ddlrt.lovable.app/embed/afd) bereit und beschreibt sie [hier](https://nius.de/politik/verfassungsschutzgutachten-volltext-afd-gesichert-rechtsextrem). Dies ist **keine** amtliche Veröffentlichung und keine Bewertung der Einstufung der AfD.

## Was hier bereits vorliegt

- `data/pages.json`: seitenweise Quell-URLs und SHA-256-Prüfsummen der am 15.12.2026 heruntergeladenen NIUS-Seitenbilder. Der Hash belegt *Dateiidentität*, nicht Echtheit oder Vollständigkeit des zugrunde liegenden Schriftsatzes.
- `data/afd.sqlite`: öffentlich herunterladbare SQLite-Datenbank mit 682 Seitenreferenzen und **14 an unterschiedlichen Seitenbildern abgeglichenen Fundstellen**. Die ursprünglichen Posts und Videos wurden nicht unabhängig geprüft. Keine OCR-Volltexte oder ungesichteten Kandidaten enthalten.
- `index.html`, `site.js`, `vendor/sql.js/`: statische Seitennavigation, die SQLite im Browser mit sql.js/WASM abfragt; die Bibliothek ist MIT-lizenziert (Lizenz im Vendor-Verzeichnis). Keine Seitenbilder werden hier gehostet.
- `data/evidence.json` und `data/evidence.schema.json`: versionierte Struktur für 14 Fundstellen mit getrennten Akteuren, Quellen, Provenienz und Belegverweisen. `reviewed` bestätigt nur den Abgleich am Schriftsatzbild, nicht die Primärquelle.
- `scripts/download_report.py`: lädt 682 WebP-Seitenbilder mit Wiederaufnahme/Validierung und erzeugt daraus eine **bildbasierte Rekonstruktion** als PDF (nicht das Original-PDF).
- `scripts/ocr_report.py`: führt lokales Tesseract-OCR (`deu+eng`) je Bildseite aus; schreibt seitenweise TXT-Dateien, einen Volltext mit Seitenmarkern und eine Zeichenzahl-Kontrolle.
- `scripts/extract_candidates.py`: findet OCR-Belegverweise mit Seitenanker, Bild-Hash und Kontext; schreibt **nur lokal** `local/candidates.jsonl` und macht daraus keine Behauptungen.
- `scripts/build_database.py`: validiert die 682 Quellenreferenzen und erstellt SQLite nur aus `reviewed`-Einträgen; bei `draft` in der öffentlichen JSON-Datei bricht der Build ab. Entwürfe bleiben unter `local/`.
- `scripts/build_manifest.py`: reproduziert den Seitenindex aus dem Viewer-Bundle und lokal gespeicherten Bildern, ohne das Dokument mitzuveröffentlichen.
- `Makefile` und `requirements.txt`: versionieren die Schritte und Python-Abhängigkeiten; die Viewer-Bundle- und Sprachmodell-Downloads werden anhand fixer SHA-256-Werte geprüft.

**Nicht im öffentlichen Repository:** Seitenbilder, rekonstruierte PDF, vollständiger OCR-Text und automatisch extrahierte Personendaten. Die Rechte an der Drittquelle und die Veröffentlichung personenbezogener Inhalte müssen vor einem Upload geklärt werden. OCR und KI-Zuordnungen sind Arbeitsmaterial; Zitate, Namen, Kontext und Seitenbezug sind gegen das Bild zu prüfen. Dieses Repository lizenziert keine Inhalte Dritter.

## Geplanter Ablauf

1. OCR lokal pro Seite mit deutscher Texterkennung erzeugen. Ergebnis mit stabilen Seitenmarkern ablegen und unsichere Stellen markieren. Der bisherige lokale Lauf lieferte 682 Textdateien; Seite 261 ist wegen überwiegend bildlicher Inhalte als `pruefen` markiert.
2. Mit `make candidates WORK=/pfad/zum/lokalen/download` Belegnummern im OCR erkennen. Der aktuelle Lauf fand 1117 **Verweisanker** auf 469 Seiten: weder 1117 unterschiedliche Belege noch verifizierte Aussagen. Die Kandidatendatei bleibt gitignoriert.
3. Aussagen/Belege einzeln prüfen und erfassen: wer äußerte was, wann, auf welcher Primärquelle beruht das Zitat? `page_refs` bezieht sich auf den Viewer, nicht automatisch auf die gedruckte Seitenzählung.
4. Die **Behauptung im Schriftsatz** von einer eigenen **Prüfung/Einordnung** trennen. Identitäten und Attributionen nie nur aus OCR ableiten; Entwürfe ausschließlich unter `local/` speichern.
5. Erst nach dokumentiertem Einzelabgleich am Seitenbild ausgewählte Belege in `data/evidence.json` übernehmen und `make database` ausführen. Korrekturen bleiben über Git-Historie nachvollziehbar; Quellenlinks und Bild-Hashes erhalten. Die Website behauptet keinen Vollständigkeitsgrad für Belege.

## Datenschema und Reproduzierbarkeit

`data/evidence.json` enthält `entries` gemäß `data/evidence.schema.json`; das relationale Modell und Beispielabfragen sind in [docs/schema.md](docs/schema.md) erklärt. Für die nächste größere Stichprobe sind [Prüfablauf](docs/review-workflow.md) und [versionierter Unteragenten-Auftrag](prompts/review-evidence-batch.md) dokumentiert. Jede veröffentlichte Fundstelle braucht einen stabilen Schlüssel, genaue Seitenangaben, Quelle und Prüfstatus. `reviewed` bedeutet hier **nur Abgleich des Wortlauts und der Zuordnung mit dem veröffentlichten Schriftsatzbild**; eine unabhängige Bestätigung der ursprünglichen Quelle muss separat erfolgen und im Prüfhinweis stehen. `claim_in_filing` dokumentiert ausschließlich die Einordnung im Schriftsatz; `editorial_assessment` ist eine separate Analyse. Ein Name im Dokument ist noch kein Beweis gegen diese Person.

Voraussetzungen: Linux/macOS, `make`, `curl`, `sha256sum`, `uv`, Python 3 und Tesseract 5. Der erste Lauf lädt rund 115 MB Seitenbilder und erzeugt eine PDF von rund 180 MB. Alle generierten Dokumente und OCR-Texte landen im **gitignorierten** `local/`-Verzeichnis. Das Viewer-Bundle und die Sprachmodelle sind durch SHA-256 festgelegt; ändert sich der Upstream, müssen URL und Hash nach Prüfung explizit aktualisiert werden.

```bash
make deps        # Python-Abhängigkeiten in .venv installieren
make download    # Bundle verifizieren und alle 682 Seiten lokal laden
make manifest    # data/pages.json mit SHA-256 der Bilder bauen
make pdf         # local/afd-klageerwiderung-rekonstruktion.pdf (Bild-PDF)
make ocr         # local/ocr/volltext.txt, local/ocr/pages/*.txt, qualitaet.tsv
make candidates  # local/candidates.jsonl: OCR-Verweise, ungeprüft, nicht publizieren
make database    # data/afd.sqlite: nur geprüfte Belege und Quellenindex
make test        # Daten- und Skriptprüfungen
make serve       # statische Seite lokal unter http://127.0.0.1:8768/
```

`make all` erledigt Download, Manifest, PDF, OCR, Kandidaten und SQLite. `make download` und `make ocr` können nach Unterbrechungen erneut laufen; bereits valide Seiten werden übersprungen. Die OCR ist **nicht** das Originaldokument und braucht einen Abgleich mit den Bildern. Die PDF ist bildbasiert, nicht automatisch durchsuchbar. Vor einem Commit von `data/pages.json`, `data/evidence.json` oder `data/afd.sqlite` den generierten Diff und die Prüfstatus kontrollieren.

## Website

Die statische Seite funktioniert ohne Server-API und lädt `data/afd.sqlite` vollständig in den Browser. SQLite-Anfragen laufen dort über die lokal mitgeführte MIT-lizenzierte Bibliothek sql.js 1.17.0 (WASM). Über der Trefferliste zeigt ein Balkendiagramm die Jahresverteilung **der aktuellen Suchergebnisse**; die Jahresbasis folgt der Auswahl „Quellenveröffentlichung“ oder „Vorgang“. Bei mehreren passenden Quellen verwendet es pro Fundstelle das früheste passende Veröffentlichungsjahr; ein unbekanntes Vorgangsdatum erscheint als „Ohne Jahr“. **Jeder Besucher kann die gesamte veröffentlichte Datenbank herunterladen.** Für GitHub Pages ist `main` aus dem Repository-Root veröffentlicht. Rohbilder, Rekonstruktions-PDF, OCR und ungeprüfte Kandidaten gehören nicht in die Git-Historie. Eine Freigabe zur technischen Downloadbarkeit ersetzt keine Rechteprüfung für Drittinhalte.

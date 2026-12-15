# AfD-Beweise: nachvollziehbarer Quellenindex

Ein öffentliches, **vorläufiges** Arbeitsprojekt zur Klageerwiderung vom 4. Dezember 2026 im Verfahren vor dem VG Köln (13 K 3895/25). NIUS stellt [682 Seiten als Bilder](https://can-puvg-dfssae-ddlrt.lovable.app/embed/afd) bereit und beschreibt sie [hier](https://nius.de/politik/verfassungsschutzgutachten-volltext-afd-gesichert-rechtsextrem). Dies ist **keine** amtliche Veröffentlichung und keine Bewertung der Einstufung der AfD.

**Einstieg in die Architektur:** [Datenfluss, Mermaid-Diagramme, Status und Git/Lokal-Grenze](docs/process-model.md). `evidence.json` ist die redaktionelle Eingabe für bildgeprüfte Einträge; `ocr_candidates.json` ist das getrennte Statusledger für OCR-Belegverweise (ungeprüft, nur Belegzeile geprüft, Zuordnung offen oder als Fundstelle übernommen); `afd.sqlite` ist die aus beiden erzeugte öffentliche Suchdatenbank.

## Was hier bereits vorliegt

- `data/pages.json`: seitenweise Quell-URLs und SHA-256-Prüfsummen der am 15.12.2026 heruntergeladenen NIUS-Seitenbilder. Der Hash belegt *Dateiidentität*, nicht Echtheit oder Vollständigkeit des zugrunde liegenden Schriftsatzes.
- `data/afd.sqlite`: öffentlich herunterladbare SQLite-Datenbank mit 682 Seitenreferenzen, **125 am Schriftsatzbild geprüften Fundstellen** und **68 OCR-Verweisankern ohne freigegebenes Zitat**. Das Ledger mit 180 ausgewählten Ankern unterscheidet zehn noch nicht einzeln geprüfte, 38 nur als Belegzeile gesehene, 20 offene Zuordnungen, 111 zu Fundstellen beförderte und einen wegen falscher OCR-Belegnummer verworfenen Anker. Die ursprünglichen Posts und Videos wurden nicht unabhängig geprüft. Kein OCR-Volltext enthalten.
- `index.html`, `site.js`, `vendor/sql.js/`: statische Seitennavigation, die SQLite im Browser mit sql.js/WASM abfragt; die Bibliothek ist MIT-lizenziert (Lizenz im Vendor-Verzeichnis). Keine Seitenbilder werden hier gehostet.
- `data/evidence.json` und `data/evidence.schema.json`: versionierte Struktur für 125 Fundstellen mit getrennten Akteuren, Quellen, Provenienz und Belegverweisen. `reviewed` bestätigt nur den Abgleich am Schriftsatzbild, nicht die Primärquelle.
- `data/page_break_audit.json`: Gegenprüfung aller 38 veröffentlichten Fundstellen mit mehrseitigen Seitenverweisen am Bild: fünf vollständig abgedruckte Zitatblöcke, ein nachträglich vervollständigter (Patrick Heinz, Beleg 108) und 32 ausdrücklich als Ausschnitte gekennzeichnete Fundstellen. Ein Ausschnitt ist **nicht** das vollständige Belegzitat. Die Originalquellen bleiben ungeprüft.
- `scripts/download_report.py`: lädt 682 WebP-Seitenbilder mit Wiederaufnahme/Validierung und erzeugt daraus eine **bildbasierte Rekonstruktion** als PDF (nicht das Original-PDF).
- `scripts/ocr_report.py`: führt lokales Tesseract-OCR (`deu+eng`) je Bildseite aus; schreibt seitenweise TXT-Dateien, einen Volltext mit Seitenmarkern und eine Zeichenzahl-Kontrolle.
- `scripts/extract_candidates.py`: findet OCR-Belegverweise mit Seitenanker, Bild-Hash und Kontext; schreibt **nur lokal** `local/candidates.jsonl` und macht daraus keine Behauptungen.
- `scripts/index_ocr_candidates.py`, `data/ocr_candidates.json`, `data/ocr_inventory.json` und `data/page_reviews.json`: deterministischer, versionierter Arbeitsstand für OCR-Verweise und seitenweise dokumentierte Vollprüfungen. Kein Kandidat wird als Bildzitat behandelt.
- `scripts/build_database.py`: validiert 682 Seitenreferenzen und getrennte Statusmodelle, baut SQLite aus bildgeprüften `evidence`-Einträgen **und separat gekennzeichneten** OCR-Verweisen; bei `draft` in der Evidence-Datei bricht der Build ab. Prüfentwürfe bleiben unter `local/`.
- `scripts/build_manifest.py`: reproduziert den Seitenindex aus dem Viewer-Bundle und lokal gespeicherten Bildern, ohne das Dokument mitzuveröffentlichen.
- `Makefile` und `requirements.txt`: versionieren die Schritte und Python-Abhängigkeiten; die Viewer-Bundle- und Sprachmodell-Downloads werden anhand fixer SHA-256-Werte geprüft.

**Nicht im öffentlichen Repository:** Seitenbilder, rekonstruierte PDF, vollständiger OCR-Text und aus OCR abgeleitete Personen-/Rollen-Facetten. **Öffentlich sind kurze OCR-Belegzeilen und der differenzierte Prüfstand der 180 ausgewählten Anker; bildgesehene Belegzeilen ohne eigenständiges Zitat bleiben von Fundstellen getrennt.** Die Rechte an Drittinhalten und mögliche personenbezogene Angaben sind nicht abschließend geprüft. OCR und KI-Zuordnungen sind kein Ersatz für einen Abgleich von Zitaten, Namen, Kontext und Seitenbezug mit dem Bild. Dieses Repository lizenziert keine Inhalte Dritter.

## Geplanter Ablauf

1. OCR lokal pro Seite mit deutscher Texterkennung erzeugen. Ergebnis mit stabilen Seitenmarkern ablegen und unsichere Stellen markieren. Der bisherige lokale Lauf lieferte 682 Textdateien; Seite 261 ist wegen überwiegend bildlicher Inhalte als `pruefen` markiert.
2. Mit `make candidates WORK=/pfad/zum/lokalen/download` Belegnummern im OCR erkennen. Der aktuelle Lauf fand 1117 **Verweisanker** auf 469 Seiten: weder 1117 unterschiedliche Belege noch verifizierte Aussagen. Die Kandidatendatei bleibt gitignoriert.
3. Mit `make index-candidates COUNT=50 BATCH_ID=ocr-pilot-001` einzelne Anker als **ungeprüfte** Suchhinweise in das dauerhafte Ledger aufnehmen. Vergebene IDs werden nicht erneut genommen; das Seiteninventar verhindert das Vergessen bearbeiteter Seiten. Keine Akteurs-, Quellen- oder Jahresattribute aus OCR ableiten.
4. Optional und ausdrücklich getrennt: Wortlaut, Zugehörigkeit zur Belegnummer und Rollen **am Seitenbild** einzeln prüfen. Als neue `evidence`-Fundstelle erfassen und den Kandidatenstatus auf `image_reviewed` setzen **nur**, wenn Wortlaut und Beleggrenze freigegeben sind. Bloße Belegzeilen als `citation_checked` und offene Zuordnungen als `needs_adjudication` mit Datum und Prüfvermerk sichtbar halten. Die **Behauptung im Schriftsatz** bleibt von einer eigenen **Prüfung/Einordnung** getrennt.
5. Die Originalquelle erst nach separatem Abruf als primär geprüft markieren. Eine einzelne geprüfte Fundstelle macht nicht die gesamte Seite zu `complete`; dafür braucht es einen datierten Vollprüfvermerk. [Ausführliches Prozessmodell](docs/process-model.md).

## Datenschema und Reproduzierbarkeit

`data/evidence.json` enthält `entries` gemäß `data/evidence.schema.json`; das relationale Modell und Beispielabfragen sind in [docs/schema.md](docs/schema.md) erklärt. Für den 100er-Batch wurden [Anker-Auswahl](scripts/select_review_worklist.py), [versionierter Einzelprüfauftrag](prompts/review-ocr-candidate-batch-100.md), [unabhängiger Bild-Gegenprüfauftrag](prompts/qc-ocr-candidate-batch-100.md) und [Audit](scripts/audit_individual_reviews.py) verwendet; die ausführlichen Entwürfe und Korrekturen bleiben lokal. Jede veröffentlichte Fundstelle braucht einen stabilen Schlüssel, genaue Seitenangaben, Quelle und Prüfstatus. `reviewed` bedeutet hier **nur Abgleich des Wortlauts und der Zuordnung mit dem veröffentlichten Schriftsatzbild**; eine unabhängige Bestätigung der ursprünglichen Quelle muss separat erfolgen und im Prüfhinweis stehen. `claim_in_filing` dokumentiert ausschließlich die Einordnung im Schriftsatz; `editorial_assessment` ist eine separate Analyse. Ein Name im Dokument ist noch kein Beweis gegen diese Person.

Voraussetzungen: Linux/macOS, `make`, `curl`, `sha256sum`, `uv`, Python 3 und Tesseract 5. Der erste Lauf lädt rund 115 MB Seitenbilder und erzeugt eine PDF von rund 180 MB. Alle generierten Dokumente und OCR-Texte landen im **gitignorierten** `local/`-Verzeichnis. Das Viewer-Bundle und die Sprachmodelle sind durch SHA-256 festgelegt; ändert sich der Upstream, müssen URL und Hash nach Prüfung explizit aktualisiert werden.

```bash
make deps        # Python-Abhängigkeiten in .venv installieren
make download    # Bundle verifizieren und alle 682 Seiten lokal laden
make manifest    # data/pages.json mit SHA-256 der Bilder bauen
make pdf         # local/afd-klageerwiderung-rekonstruktion.pdf (Bild-PDF)
make ocr         # local/ocr/volltext.txt, local/ocr/pages/*.txt, qualitaet.tsv
make candidates  # local/candidates.jsonl: OCR-Anker, ungeprüft, nicht publizieren
.venv/bin/python scripts/index_ocr_candidates.py --count 100 --batch-id NEUE_INDEX_ID --exclude-local-reviews local/reviews  # weitere OCR-Hinweise ohne ältere Entwürfe
make database    # data/afd.sqlite: getrennte geprüfte Fundstellen und ungeprüfte OCR-Hinweise
make test        # Daten- und Skriptprüfungen
make serve       # statische Seite lokal unter http://127.0.0.1:8768/
```

`make all` erledigt Download, Manifest, PDF, OCR, Kandidaten und SQLite. `make download` und `make ocr` können nach Unterbrechungen erneut laufen; bereits valide Seiten werden übersprungen. Die OCR ist **nicht** das Originaldokument und braucht einen Abgleich mit den Bildern. Die PDF ist bildbasiert, nicht automatisch durchsuchbar. Vor einem Commit von `data/pages.json`, `data/evidence.json` oder `data/afd.sqlite` den generierten Diff und die Prüfstatus kontrollieren.

## Website

Die ausklappbare Statistik vor den Suchfiltern zählt Dokumentseiten, lokal erkannte und öffentlich indexierte OCR-Anker sowie individuelle Prüfentscheidungen direkt aus der SQLite-Datenbank. Seiten mit einer geprüften Fundstelle oder einem geprüften Anker gelten nicht automatisch als vollständig bearbeitet. Die Trefferliste zeigt **24 Einträge je Seite**, während Gesamtzahlen und Balkendiagramm den ganzen gefilterten Datenbestand berücksichtigen. Das Akteursmenü wird aus den bildgeprüften Datenbankeinträgen befüllt und startet mit „Alle“; ein ausgewählter Akteur schließt OCR-Verweise ohne sichere Akteurszuordnung aus. OCR-Belegzeilen können zwar Namen und Datumsangaben enthalten, doch diese sind nicht verlässlich als Akteur bzw. Veröffentlichungs-, Vorgangs-, Abruf- oder Sammlungsdatum strukturiert. Deshalb erscheinen OCR-Verweise im Zeitstrahl als „Ohne Jahr“, bis solche Felder geprüft und getrennt erfasst wurden.

Die statische Seite funktioniert ohne Server-API und lädt `data/afd.sqlite` vollständig in den Browser. SQLite-Anfragen laufen dort über die lokal mitgeführte MIT-lizenzierte Bibliothek sql.js 1.17.0 (WASM). Über der Trefferliste zeigt ein Balkendiagramm die Jahresverteilung **der aktuellen Suchergebnisse**; die Jahresbasis folgt der Auswahl „Quellenveröffentlichung“ oder „Vorgang“. Bei mehreren passenden Quellen verwendet es pro Fundstelle das früheste passende Veröffentlichungsjahr; ein unbekanntes Vorgangsdatum erscheint als „Ohne Jahr“. **Jeder Besucher kann die gesamte veröffentlichte Datenbank herunterladen.** Für GitHub Pages ist `main` aus dem Repository-Root veröffentlicht. Rohbilder, Rekonstruktions-PDF und **OCR-Volltext** gehören nicht in die Git-Historie; ausgewählte kurze OCR-Belegzeilen sind mit Prüfstatus und Seitenbezug ausdrücklich im versionierten Ledger enthalten. Eine Freigabe zur technischen Downloadbarkeit ersetzt keine Rechteprüfung für Drittinhalte.

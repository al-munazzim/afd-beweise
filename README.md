# AfD-Beweise: nachvollziehbarer Quellenindex

Ein öffentliches, **vorläufiges** Arbeitsprojekt zur Klageerwiderung vom 4. Dezember 2026 im Verfahren vor dem VG Köln (13 K 3895/25). NIUS stellt [682 Seiten als Bilder](https://can-puvg-dfssae-ddlrt.lovable.app/embed/afd) bereit und beschreibt sie [hier](https://nius.de/politik/verfassungsschutzgutachten-volltext-afd-gesichert-rechtsextrem). Dies ist **keine** amtliche Veröffentlichung und keine Bewertung der Einstufung der AfD.

## Was hier bereits vorliegt

- `data/pages.json`: seitenweise Quell-URLs und SHA-256-Prüfsummen der am 15.12.2026 heruntergeladenen NIUS-Seitenbilder. Der Hash belegt *Dateiidentität*, nicht Echtheit oder Vollständigkeit des zugrunde liegenden Schriftsatzes.
- `index.html`: einfache Seitennavigation zu den externen Quellen und Platz für später **geprüfte** Belege. Keine Seitenbilder werden hier gehostet.
- `data/evidence.json` und `data/evidence.schema.json`: versionierte Struktur für Belege; noch keine als geprüft ausgegebenen Einzelbelege.
- `scripts/download_report.py`: lädt 682 WebP-Seitenbilder mit Wiederaufnahme/Validierung und erzeugt daraus eine **bildbasierte Rekonstruktion** als PDF (nicht das Original-PDF).
- `scripts/ocr_report.py`: führt lokales Tesseract-OCR (`deu+eng`) je Bildseite aus; schreibt seitenweise TXT-Dateien, einen Volltext mit Seitenmarkern und eine Zeichenzahl-Kontrolle.
- `scripts/build_manifest.py`: reproduziert den Seitenindex aus dem Viewer-Bundle und lokal gespeicherten Bildern, ohne das Dokument mitzuveröffentlichen.
- `Makefile` und `requirements.txt`: versionieren die Schritte und Python-Abhängigkeiten; die Viewer-Bundle- und Sprachmodell-Downloads werden anhand fixer SHA-256-Werte geprüft.

**Nicht im öffentlichen Repository:** Seitenbilder, rekonstruierte PDF, vollständiger OCR-Text und automatisch extrahierte Personendaten. Die Rechte an der Drittquelle und die Veröffentlichung personenbezogener Inhalte müssen vor einem Upload geklärt werden. OCR und KI-Zuordnungen sind Arbeitsmaterial; Zitate, Namen, Kontext und Seitenbezug sind gegen das Bild zu prüfen. Dieses Repository lizenziert keine Inhalte Dritter.

## Geplanter Ablauf

1. OCR lokal pro Seite mit deutscher Texterkennung erzeugen. Ergebnis mit stabilen Seitenmarkern ablegen und unsichere Stellen markieren.
2. Aussagen/Belege einzeln erfassen: wer äußerte was, wann, auf welcher Primärquelle beruht das Zitat? `page_refs` bezieht sich auf den Viewer, nicht automatisch auf die gedruckte Seitenzählung.
3. Die **Behauptung im Schriftsatz** von einer eigenen **Prüfung/Einordnung** trennen. Identitäten und Attributionen nie nur aus OCR ableiten; bei Unklarheit `draft` belassen.
4. Erst nach menschlicher Gegenprüfung ausgewählte Belege veröffentlichen. Korrekturen bleiben über Git-Historie nachvollziehbar; Quellenlinks und Bild-Hashes erhalten.
5. Suche nach Namen, Quellentyp, Seitenzahl und Status erst mit geprüften Datensätzen befüllen. Die Seite behauptet keinen Vollständigkeitsgrad für Belege.

## Datenschema und Reproduzierbarkeit

`data/evidence.json` enthält `entries` gemäß `data/evidence.schema.json`. Jede veröffentlichte Fundstelle braucht einen stabilen Schlüssel, genaue Seitenangaben, Quelle und Prüfstatus. `claim_in_filing` dokumentiert ausschließlich die Einordnung im Schriftsatz; `editorial_assessment` ist eine separate Analyse. Ein Name im Dokument ist noch kein Beweis gegen diese Person.

Voraussetzungen: Linux/macOS, `make`, `curl`, `sha256sum`, `uv`, Python 3 und Tesseract 5. Der erste Lauf lädt rund 115 MB Seitenbilder und erzeugt eine PDF von rund 180 MB. Alle generierten Dokumente und OCR-Texte landen im **gitignorierten** `local/`-Verzeichnis. Das Viewer-Bundle und die Sprachmodelle sind durch SHA-256 festgelegt; ändert sich der Upstream, müssen URL und Hash nach Prüfung explizit aktualisiert werden.

```bash
make deps        # Python-Abhängigkeiten in .venv installieren
make download    # Bundle verifizieren und alle 682 Seiten lokal laden
make manifest    # data/pages.json mit SHA-256 der Bilder bauen
make pdf         # local/afd-klageerwiderung-rekonstruktion.pdf (Bild-PDF)
make ocr         # local/ocr/volltext.txt, local/ocr/pages/*.txt, qualitaet.tsv
make test        # Daten- und Skriptprüfungen
make serve       # statische Seite lokal unter http://127.0.0.1:8768/
```

`make all` erledigt Download, Manifest, PDF und OCR. `make download` und `make ocr` können nach Unterbrechungen erneut laufen; bereits valide Seiten werden übersprungen. Die OCR ist **nicht** das Originaldokument und braucht einen Abgleich mit den Bildern. Die PDF ist bildbasiert, nicht automatisch durchsuchbar. Vor einem Commit von `data/pages.json` den generierten Diff prüfen.

## Website

Die statische Seite funktioniert ohne Server-API. Für GitHub Pages kann `main` aus dem Repository-Root veröffentlicht werden. **Ein öffentliches Pages-Deployment macht die Indexdaten weltweit abrufbar, auch wenn ein Repository später privat wäre.** Die Rohdateien und der lokale OCR-Lauf gehören nicht in die Git-Historie.

# Prozessmodell: OCR-Verweise → geprüfte Quellen

## Zwei unabhängige Achsen

**Belegstatus (pro Kandidat):**

1. `ocr_discovered`: `local/candidates.jsonl` enthält nur einen maschinell erkannten Beleganker; insgesamt 1117 Anker auf 469 von 682 Viewer-Seiten. Dies ist weder ein Zitat noch eine bestätigte Quelle.
2. `ocr_unverified`: Ein bewusst ausgewählter Anker wird mit stabiler ID, Viewer-Seite, Belegnummer, Bildhash, OCR-*Belegzeilen*-Ausschnitt und Batch-ID in `data/ocr_candidates.json` versioniert. Die Datenbank speichert ihn in `ocr_candidates`, **ohne** Akteur, Zitat, Originalquelle oder behaupteten Quellenzeitpunkt. Der OCR-Ausschnitt kann Fehler enthalten; Anzeige und Suche müssen das klar markieren.
3. `image_reviewed`: Erst nach Sichtprüfung von Wortlaut, Rolle, zugehöriger Belegzeile und Kontext am WebP-Bild wird ein eigener strukturierter Eintrag in `data/evidence.json` übernommen. Der Kandidat erhält im Ledger den Status `image_reviewed`, statt gelöscht zu werden. Die Datenbank bildet `evidence` mit `sources`, `actors`, `filing_citations` und `evidence_pages`; das ist **keine** unabhängige Bestätigung des Originalposts.
4. `primary_checked`: Optionaler, separater Prüfschritt der Originalquelle. Der Quellenstatus `sources.verification` muss erst nach dokumentiertem tatsächlichem Abruf und Abgleich gesetzt werden.
5. `rejected`: Ein OCR-Anker kann als irreführend, dupliziert oder nicht zuordenbar verworfen werden; die ID und der Grund bleiben als Arbeitsvermerk erhalten, statt ihn beim nächsten Lauf wiederzuentdecken.

**Seitenstatus (pro Viewer-Seite):** `data/ocr_inventory.json` hält für jede der 682 Seiten die Zahl erkannter Beleganker und den Bildhash. `page_progress` zählt daraus offene indexierte OCR-Kandidaten und bildgeprüfte *Fundstellen* auf der Seite. Das ist **keine vollständige Seitenprüfung**: Erst ein expliziter Eintrag mit Reviewer/Datum in `data/page_reviews.json` setzt `full_review_status=complete`. Auch eine Seite ohne OCR-Anker ist bis dahin nicht als fertig anzusehen. Die Website zeigt diese Zahlen getrennt und verwendet „nicht vollständig geprüft“, solange keine solche Freigabe vorliegt.

## Wiederaufnahme ohne doppelte Arbeit

- `scripts/index_ocr_candidates.py` liest die versionierten Bestände und wählt deterministisch bislang **nicht gespeicherte IDs**. Belegnummern werden nur innerhalb der jeweiligen Viewer-Seite mit bereits geprüften Zitaten abgeglichen; eine Belegnummer allein ist kein global eindeutiger Quellenschlüssel.
- Zuerst werden Seiten ohne bislang indexierten OCR-Kandidaten genommen, danach weitere Anker auf bereits bearbeiteten Seiten. Innerhalb eines Batches wird höchstens eine neue Seite pro Anker gewählt. Ein vorhandener `batch_id` darf nicht erneut verwendet werden.
- Das Inventar muss bei Folgeläufen byteinhaltlich zu Manifest und OCR-Ankern passen; eine geänderte OCR-Version stoppt mit Fehler statt alte IDs stillschweigend neu zu deuten. `data/ocr_candidates.json` ist das dauerhafte Statusledger, nicht eine temporäre Agenten-Notiz.
- Wird ein Kandidat später bildgeprüft, wird **derselbe Ledger-Datensatz** auf `image_reviewed` gesetzt und der neue Evidence-Eintrag erhält die korrekte Seiten-/Belegreferenz. Beim nächsten Lauf werden alle gespeicherten IDs unabhängig vom Status übersprungen. Doppelte *Originalquellen* auf verschiedenen Seiten erfordern zusätzlich eine Identitätsprüfung; OCR-IDs allein können sie nicht deduplizieren.

## Reproduzierbare Befehle und Qualitätsgrenzen

```bash
make candidates  # lokale OCR-Anker (nur wenn OCR noch nicht vorhanden)
make index-candidates COUNT=50 BATCH_ID=ocr-pilot-001
make database test
```

Für einen Folgebatch `BATCH_ID` explizit ändern; kein erneuter Lauf mit derselben ID. Der erste Pilot nimmt 50 Anker auf 50 Seiten auf. Der Datenbank-Build prüft Seitenhashes, eindeutige IDs, Statusübergänge und referenzielle Integrität; Tests prüfen die Trennung von 14 bildgeprüften Fundstellen und 50 **ungeprüften OCR-Verweisen**. `reviewed` darf nur in `evidence` stehen; OCR-Zeilen werden nicht als wahre Zitate oder Rollen ausgegeben. Die vorhandenen 100 vorbereiteten Bildprüfungsentwürfe bleiben weiterhin lokal und werden in diesem Pilot **nicht** veröffentlicht.

**Messung:** Die reine Auswahl wird separat von Build, Tests, UI-Prüfung und Pages-Veröffentlichung gemessen. Damit ist eine schnelle OCR-Indizierung nicht mit der Dauer einer Sichtprüfung zu verwechseln. Die tatsächlichen Zeiten dieses Piloten stehen im versionierten Laufprotokoll `data/process_runs.json`.

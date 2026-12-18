# Architektur und Prozessmodell

**Kurzfassung:** Das Projekt führt einen öffentlichen *Suchindex zum Schriftsatz*, nicht eine eigene Sammlung verifizierter Originalposts. Es gibt zwei bewusst getrennte Arten von Treffern: (1) **am veröffentlichten Schriftsatzbild geprüfte Fundstellen** in `data/evidence.json`; (2) **OCR-Belegverweise ohne freigegebenes Zitat** in `data/ocr_candidates.json`, mit jeweils eigenem Bildprüfstatus. `data/afd.sqlite` ist der daraus erzeugte, öffentlich herunterladbare Suchindex. Das OCR-Rohmaterial und die Bilder sind nicht im Repository.

## Warum `evidence.json` zusätzlich zu SQLite?

`data/evidence.json` ist die **redaktionell gepflegte Eingabe** für strukturierte, am Schriftsatzbild abgeglichene Fundstellen. Ein Eintrag beschreibt Zitat *laut Schriftsatz*, Rolle des genannten Akteurs, Originalquelle *laut Schriftsatz*, Belegnummer, Viewer-Seite, Datierungen und den Prüfstatus getrennt. `data/evidence.schema.json` definiert dessen Form; der Datenbank-Build verlangt `verification_status=reviewed`. Das bedeutet **Bildabgleich im Schriftsatz**, nicht Prüfung der Originalquelle.

`data/afd.sqlite` ist dagegen ein **abgeleitetes Veröffentlichungs- und Suchartefakt**: `scripts/build_database.py` verbindet die JSON-Eingaben relational zu `evidence`, `actors`, `sources`, `filing_citations`, `ocr_candidates`, `page_progress` usw. Die statische Website lädt diese SQLite-Datei in sql.js/WASM. SQLite ist selbst ebenfalls eingecheckt, damit GitHub Pages die exakt gebaute Datei ausliefern und jeder sie herunterladen kann. **Korrekturen gehören in die JSON-Eingaben und erfordern einen neuen Build; die SQLite-Datei ist nicht der Ort für manuelle Änderungen.**

Warum nicht alles in *einer* JSON-Datei? Die OCR-Verweise haben gerade **keine** sicher zugewiesenen Akteure, Zitate, Originalquellen oder Jahresfelder. Sie in `evidence.json` zu mischen würde dessen Freigabevertrag verwässern. `data/ocr_candidates.json` ist deshalb ein getrenntes, versioniertes Arbeitsledger. Eine andere Architektur mit einer einzigen redaktionellen Datenbank wäre möglich, ist aber **nicht** der aktuelle Implementierungsstand.

```mermaid
flowchart LR
    A[NIUS-Viewer<br/>682 Seitenbilder] --> B[Lokaler Download<br/>WebP-Seitenbilder]
    B --> C[data/pages.json<br/>Viewer-Seite, URL, Bildhash]
    B --> D[Lokales OCR<br/>682 Seitentexte]
    B --> P[Privater seitenbasierter Sichtungspilot<br/>auch ohne OCR-Anker]
    P -. für diesen historischen Pilot: nach unabhängiger Bild-QC .-> Q[data/page_scans.json<br/>bestätigte Bildsichtungen]
    D --> E[local/candidates.jsonl<br/>alle erkannten OCR-Anker]
    C --> E
    E --> F[data/ocr_inventory.json<br/>Ankerzahl je Seite]
    E --> G[data/ocr_candidates.json<br/>942 ausgewählte OCR-Verweise: 669/231/38/2/2]
    B --> H[Fast-Pass: Bildabgleich + Beleg-/Dublettenkontrolle<br/>bei Unklarheit zweite Sichtung oder Hold]
    E -. Einstieg für Prüfung .-> H
    H --> I[data/evidence.json<br/>780 strukturierte Fundstellen<br/>nummerierte und unnummerierte Verweise]
    I --> J[scripts/build_database.py]
    C --> J
    F --> J
    G --> J
    K[data/page_reviews.json<br/>explizit abgeschlossene Seiten] --> J
    Q --> J
    J --> L[data/afd.sqlite<br/>öffentliches Suchartefakt]
    L --> M[GitHub Pages<br/>Suche und Download]
    N[Originalpost oder Originalvideo] -. optionale separate Primärprüfung .-> H
```

Durchgezogene Pfeile zeigen bereits verwendete Datenflüsse; die gestrichelte Primärprüfung ist **nicht** Bestandteil der OCR-Batches. **Aktueller Stand:** 942 ausgewählte OCR-Anker (669 `image_reviewed`, 231 `citation_checked`, 38 `needs_adjudication`, zwei `ocr_unverified`, zwei `rejected`) und separat 780 strukturierte Fundstellen. Die 669 und 780 sind keine austauschbaren Zahlen: Ein Anker kann mehrere Fundstellen tragen; eine Fundstelle kann mehrere Belegstellen haben. **Damals, beim frühen 180er-Stand**, waren 170 Anker einzeln am WebP-Bild angesehen worden: 111 führten zu strukturierten Fundstellen, 38 bestätigten nur eine Belegzeile, 20 erforderten weitere Zuordnung und einer wurde verworfen. Der damalige 100er-Batch wurde in zehn disjunkten Zehnergruppen unabhängig gegengeprüft; zehn Entwürfe wurden korrigiert. Für **heutige klare Fälle** gilt stattdessen ein Schriftsatzbild-Lesedurchgang mit Kontext, Beleg-/Quellen-/Dublettenkontrolle und gewöhnlichem `make database test`; eine zweite unabhängige Bild-QC und ein zusätzliches redaktionelles Gate sind keine generelle Pflicht. Spezifische Grenz-, Rollen- oder Quellenkonflikte benötigen gezielte Nachprüfung oder einen Hold. **Die Originalquellen** wurden nicht unabhängig geprüft. Ein Hash belegt die Identität einer Datei, nicht die Echtheit des Schriftsatzes oder die Richtigkeit seiner Behauptungen.

## Was ist ein OCR-Anker?

`scripts/extract_candidates.py` sucht **pro Seite** in lokalem OCR-Text nach dem Muster `Beleg Nr. <Zahl>` bzw. `Beleg Nummer <Zahl>`. Ein Treffer wird mit einem kurzen OCR-Kontext, Viewer-Seite und Bildhash gespeichert; beispielsweise bezeichnet `page-053-ref-28-01` den ersten erkannten Verweis auf „Beleg Nr. 28“ auf **Viewer-Seite 53**. Das ist ein *Fundort im maschinell erkannten Text*, weder eine überprüfte Belegnummer noch ein eigenständiges Zitat, ein sicher identifizierter Akteur oder eine eindeutige Originalquelle. Mehrere Anker können denselben Beleg oder dieselbe Originalquelle betreffen; ein OCR-Fehler kann Anker übersehen oder erzeugen.

Im vorhandenen OCR wurden **1.117 Anker auf 469 Seiten** erkannt. `data/ocr_inventory.json` hält die Ankerzahl und den Bildhash für **alle 682 Seiten**, also auch für Seiten mit null erkannten Ankern. Von **942 indexierten Ankern** sind 669 `image_reviewed`, 231 `citation_checked`, 38 `needs_adjudication`, zwei `ocr_unverified` und zwei `rejected`; die übrigen **175 OCR-Anker** sind nur im lokalen Erkennungsbestand/öffentlichen Seiteninventar gezählt, nicht einzeln im öffentlichen Ledger aufgenommen. Die versionierten historischen Einzelentscheidungen und Zeiten stehen in `data/process_runs.json`, ausführliche Prüfentwürfe und Gegenprüfkorrekturen nur lokal. OCR-Belegzeilen können Fehler und Namen/Datumsfragmente enthalten; ohne Freigabe als Fundstelle gibt es keine Akteurs- oder Jahresfacetten.

## Welche Schritte und Status gibt es?

```mermaid
stateDiagram-v2
    [*] --> OCR_erkannt: lokales OCR findet Belegmuster
    OCR_erkannt --> OCR_oeffentlich_ungeprueft: ID und Batch im Ledger aufnehmen (942 ausgewählt; 2 noch ungeprüft)
    OCR_oeffentlich_ungeprueft --> Bild_geprueft: Schriftsatzbild und Kontext prüfen (669 Anker, nicht 780 Fundstellen)
    OCR_oeffentlich_ungeprueft --> Nur_Belegzeile: Verweis am Bild (231 Anker)
    OCR_oeffentlich_ungeprueft --> Klaerung_offen: Belegzuordnung mehrdeutig (38 Anker)
    Nur_Belegzeile --> Bild_geprueft: spätere Zuordnung möglich
    Klaerung_offen --> Bild_geprueft: Klärung am Bild/mit Kontext
    OCR_oeffentlich_ungeprueft --> Verworfen: Fehler oder nicht zuordenbar (2 Anker)
    Bild_geprueft --> Primaerquelle_geprueft: Original separat abrufen und vergleichen
    Bild_geprueft --> [*]: Originalprüfung offen
    Primaerquelle_geprueft --> [*]
    Verworfen --> [*]
```

- **OCR erkannt** ist ein *lokales* Erkennungsereignis, **kein** gespeicherter öffentlicher Kandidatenstatus. Ein noch nicht ausgewählter Anker steht nur in `local/candidates.jsonl` und als Zahl im öffentlichen Seiteninventar.
- **OCR öffentlich ungeprüft** ist `ocr_candidates.status=ocr_unverified`: stabile Anker-ID, Seite, Belegnummer *laut OCR*, kurzer OCR-Ausschnitt, Bildhash und Batch-ID. Keine geprüften Akteurs-, Quellen- oder Zeitfelder.
- **Nur Belegzeile** (`citation_checked`) bestätigt die Belegstelle am Bild, **kein freigegebenes eigenständiges vollständiges Druckzitat für diesen Anker**, nicht aber die Abwesenheit eines möglichen Zitats in der ungeprüften Originalquelle. **Zuordnung offen** (`needs_adjudication`) hält eine Bildsichtung mit noch zu klärender Beleg-/Originalquellendublette fest. Beide haben Datum und begründeten Prüfvermerk im Ledger, ohne neue Akteurs- oder Jahresfacetten. Sie bleiben als Navigationshinweise suchbar. Dies bedeutet **nicht**, dass die ganze Seite geprüft wurde.
- **Bild geprüft** verlangt tatsächlichen Vergleich von Wortlaut, Belegzuordnung und Kontext am Schriftsatzbild. Danach kann ein **neuer** strukturierter Datensatz in `data/evidence.json` erscheinen (`verification_status=reviewed`) und der bisherige Kandidat im Ledger auf `image_reviewed` gesetzt werden. Der Build verlangt dann eine passende Seiten-/Belegreferenz. Dieser Übergang ist **redaktionell/manuell**, derzeit kein Ein-Kommando-Promotionsskript.
- **Primärquelle geprüft** ist ein **separater** Status der zugeordneten Originalquelle (`sources.verification=primary_checked`), nicht dasselbe wie `image_reviewed`. Alle aktuell publizierten Bildbelege sind hinsichtlich ihrer Originalposts/-videos nur `filing_only`.
- **Verworfen** (`rejected`) braucht eine Begründung im Ledger; die ID bleibt gespeichert und wird nicht erneut als neu ausgewählt. Änderungen/Korrekturen sind über Git-Historie nachvollziehbar.

**Unabhängiger Seitenstatus:** Ein einzelner OCR-Anker oder ein bildgeprüfter Auszug bedeutet *nicht*, dass die gesamte Seite abgearbeitet ist. `page_progress` zeigt pro Seite Anzahl erkannter OCR-Anker, noch als OCR-Hinweis indexierter Anker (auch `citation_checked`/`needs_adjudication`) und Bezüge bildgeprüfter Fundstellen zu Seiten. Nur ein expliziter Eintrag mit Reviewer und Datum in `data/page_reviews.json` markiert eine **vollständig** geprüfte Seite (`full_review_status=complete`); der Build verbietet dies bei noch unentschiedenen bzw. offenen Zuordnungen auf dieser Seite. Aktuell sind **null** Seiten so als vollständig freigegeben. Eine Seite mit `ocr_anchor_count=0` ist ebenfalls **nicht** automatisch abgeschlossen.

**Paralleler, bildbasierter Weg:** Der OCR-Workflow zählt erkannte Verweise; die Seitensuche arbeitet unabhängig davon in Bildern. Insgesamt 90 von 682 Seiten wurden zur Ankersuche gesichtet: 50 im historischen unabhängig QC-auditierten Pilot (48 direkte QC-Pässe, zwei nach Korrektur erneut geprüft), 40 weitere als disjunkte Single-Reads ohne zweite QC. Von den 16 neuen Single-Reads vom 2026-12-18 haben acht OCR-Anker und acht keine; daraus folgt keine Zitatfreigabe. Davon ist **eine** einzeln freigegebene, bildentdeckte Fundstelle, Beleg 242a, in `page_discovery_evidence` als Teilmenge der **780** Fundstellen markiert. **Dieser historische Seitenpilot** hatte private Entscheidung, unabhängigen QC-Pass und redaktionelles Gate; das ist keine generelle Pflicht für spätere klare OCR-Fast-Pass-Fälle. Die öffentliche zitatfreie Delta-Auditdatei dokumentiert diese Provenienz, ersetzt aber nicht die private Dateiprüfung. Das Originalvideo ist nicht geprüft (`filing_only`). Sichtungen, OCR-Anker und Fundstellen sind **nicht additiv**; weiterhin 0 Seiten vollständig geprüft. Das OCR-Inventar wird durch Bildentdeckungen nicht rückwirkend erhöht. Nur `data/page_reviews.json` erlaubt Vollseitenabschluss.

## Warum nicht einfach Seite für Seite?

**OCR wird bereits Seite für Seite erzeugt und mit Viewer-Seiten verknüpft.** Die 50er-Auswahl war dagegen ein *Pilot für einen schnellen, ausdrücklich unvollständigen Suchindex*: Das Skript überspringt gespeicherte IDs und bereits bildgeprüfte Verweise derselben Seite/Belegnummer. Es priorisiert bislang nicht indexierte Seiten und nimmt innerhalb **eines Batches höchstens einen Anker je Seite**, damit 50 verschiedene Fundorte sichtbar und das Verfahren erprobt werden. Daher sind diese 50 Seiten **angefangen, nicht fertig**. Ein zweiter Anker auf derselben Seite kann später folgen; eine Seite ohne OCR-Anker erfordert trotzdem Prüfung, wenn Vollständigkeit das Ziel ist.

**Für vollständige Dokumenterschließung ist eine seitenweise Abarbeitung sinnvoller:** feste Seitenreihenfolge 1–682, *alle* OCR-Anker und den übrigen Bildinhalt je Seite prüfen, Null-Anker-Seiten ausdrücklich durchgehen, Dubletten von Originalquellen seitenübergreifend abgleichen und erst dann eine Seite mit Prüfvermerk abschließen. Diese konsequente Vollseiten-Queue mit Freigabeoberfläche ist **noch nicht implementiert**; das aktuelle Ledger schützt einzelne ausgewählte Anker vor doppelter Aufnahme, behauptet aber keine flächendeckend erledigten Seiten. Eine OCR-Neuerkennung kann Anker-IDs verschieben; deshalb stoppt das Skript bei verändertem Inventar, statt den Bestand still zu überschreiben.

## Was ist in Git / öffentlich, was bleibt lokal?

| Datei/Ort | Git / öffentlich? | Funktion |
| --- | --- | --- |
| `data/pages.json` | Ja | 682 Viewer-URLs und Hashes, **keine** Bilder. |
| `data/ocr_inventory.json` | Ja | Hash und OCR-Ankerzahl für jede der 682 Seiten; keine Vollprüfung. |
| `data/ocr_candidates.json` | Ja | 942 ausgewählte OCR-Verweise: 669 `image_reviewed`, 231 `citation_checked`, 38 `needs_adjudication`, zwei `ocr_unverified`, zwei `rejected`. Keine Fundstellen-Zählung. |
| `data/evidence.json`, `data/evidence.schema.json` | Ja | 780 bildgeprüfte, strukturierte Fundstellen und deren JSON-Schema; mehrfach pro Anker oder auf mehreren Belegseiten möglich. |
| `data/page_break_audit.json` | Ja | 38 ursprünglich mehrseitig referenzierte Fundstellen: fünf anfangs vollständige Blöcke, ein früher ergänzter (Beleg 108), 31 jetzt vollständig wiederhergestellt und ein fälschlich als Auszug gekennzeichneter, tatsächlich vollständiger Sprecherturn. Zitatseiten und Hashes für die 32 erneuten Prüfungen. |
| `data/quote_completeness_sample.json` | Ja | Zwölf deterministisch ausgewählte einseitige Einträge am Bild mit Nachbarseiten geprüft: sechs ergänzt, vier bestätigt, bei zwei Belegen getrennte Phrasen als eigene Fundstellen publiziert. |
| `data/full_index_quote_audit.json` | Ja | Die 75 übrigen damals veröffentlichten Fundstellen individuell und unabhängig bildgeprüft: 47 verkürzte Blöcke und ein fehlender Punkt korrigiert, 21 weitere separate Phrasen veröffentlicht. Zwölf andere Kurzphrasen/Abschnitte nicht als neue Akteursbehauptung indexiert; keine Vollprüfung aller OCR-Verweise. |
| `data/ocr_batch_005_pilot10_quote_audit.json` | Ja | Kleiner v2-Pilot mit zehn neu ausgewählten OCR-Ankern: sechs Quote-Fundstellen freigegeben, vier getrennte Mehrblock-/Sprecherfälle offen; Bildseiten, Beleggrenzen und Quote-Hashes dokumentiert. |
| `data/ocr_batch_006_100_quote_audit.json` | Ja | 100 weitere OCR-Anker einzeln und unabhängig bildgeprüft: 74 volle Zitatblöcke, 19 offene Fälle und sieben reine Belegzeilen; pro Freigabe Wortlaut- und Bildhash sowie Seiten. |
| `data/page674_beleg355_release.json` | Ja | Zitatfreie Zuordnung von Beleg 355 auf Viewer-S. 674 zu `page-674-ref-355-02` (Rohordinal 1115); Artikel sekundär, Rede ungeprüft; keine neue Seitensichtung. |
| `data/page428_numbered_release.json` | Ja | Zitatfreie Zuordnung des wiedergefundenen rohen OCR-Ankers `page-429-ref-406-01` (Rohordinal 659) zur eigenständigen AfD-Berlin-Fundstelle: Druckzitat auf Viewer-S. 428, Belegzeile 406 auf S. 429. Kein Bildseitenfund aus den Single-Reads; Original-Facebook-Post ungeprüft. |
| `data/page256_numbered_release.json` | Ja | Zitatfreie Zuordnung eines weiteren nummerierten Bildfundes auf Seite 256 zu Beleg 175 auf Seite 257; Quelle und Belegzitation bereits vorhanden, kein zusätzlicher OCR-Anker und keine neue Seiten-Sichtung. |
| `data/unnumbered_parliamentary_wave.json` | Ja | Zitatfreie Zuordnung von 13 getrennten Parlamentszitaten ohne gedruckte Belegnummer; Protokollzeile zu Curio (5) auf der Folgeseite 356. Private Bildleads, keine unabhängig geprüften Originalprotokolle und keine neuen OCR-Anker oder Seiten-Sichtungen. |
| `data/hold_rescue_release.json` | Ja | Zwei später freigegebene historische Holds; die frühere Freigabedatei mit 23 Holds bleibt als Schnappschuss unverändert. |
| `data/unnumbered_secondary_wave.json` | Ja | Zitatfreie Zuordnung von sechs weiteren unnummerierten Zitaten (vier Gutachten-Sekundärreferenzen, zwei Facebook-Screenshots); Originalquellen nicht unabhängig geprüft, kein Beleg Nr. und keine neuen OCR-Anker/Sichtungen. |
| `data/unnumbered_parliamentary_wave2.json` | Ja | Zitatfreie Zuordnung von neun eigenständigen parlamentarischen Fundstellen zu ihren Druck- und Referenzseiten; Originalprotokolle ungeprüft. |
| `data/ocr_triage_closeout.json` | Ja | Zitatfreie Aggregatbilanz der ursprünglichen 455er-Auswahl, getrennt von heutigen 942 Ledger-Ankern und 780 Fundstellen; keine privaten Einzelentscheidungen. |
| `data/page_reviews.json` | Ja | Explizite Vollseitenfreigaben; momentan leere Liste (0 von 682). |
| `data/page_scans.json` | Ja | Nur anhand des separaten QC-Audits attestierte Seiten-Sichtungen zur Ankersuche; keine Zitate. |
| `data/page_single_read_sightings.json` | Ja | 40 disjunkte einmalige Bildsichtungen (darunter 16 neue vom 2026-12-18: acht mit, acht ohne OCR-Anker) mit Seiten-/Manifesthash, Datum und Erstleser-Handle; keine unabhängige QC, keine Zitate und keine Vollseitenfreigabe. Der öffentliche Hash allein beweist weder tatsächliche Bildbytes noch privaten Bildabgleich. |
| `data/page_scan_pilot_20261217_audit.json` | Ja | Zitatfreier Nachweis je Seite/Bildhash mit SHA-256 der privaten Erstpass-, QC- und ggf. Korrekturdatei sowie unterschiedlichen Reviewer-Handles und `qc: pass`; der Build prüft Zuordnung und Form, **nicht** das Originalbild oder die privaten Dateien. |
| `data/afd.sqlite` | Ja | Aus diesen Eingaben gebauter vollständiger öffentlicher DB-Download. |
| `data/process_runs.json` | Ja | Messung der automatischen Auswahl sowie der ersten zehn, zweimal 30, des früheren 100er-Blocks, des v2-Zehner-Pilots und des neuen 100er-Blocks; dessen Teil 9 erfasst nur einen zweiten Bilddurchgang als Einzelprüfzeit. Keine Messung einer vollständigen Seiten- oder Primärquellenprüfung. |
| `scripts/`, `prompts/`, `docs/`, `index.html`, `site.js`, `vendor/sql.js/` | Ja | Verfahren, Auftrag, Dokumentation und Website; die verwendete WASM-Bibliothek ist mit Lizenz eingecheckt. |
| `local/candidates.jsonl`, `local/reviews/`; Bilder/OCR z. B. unter `~/downloads/afd-gutachten-2026/pages/` und `~/downloads/afd-gutachten-2026/ocr/` | **Nein**, gitignoriert oder außerhalb des Repos | Alle erkannten Anker, Arbeitslisten/Prüfentwürfe, Seitenbilder und vollständiges OCR. Das Makefile nutzt standardmäßig `WORK=local`; ein anderer Download-/OCR-Ordner ist über `WORK=...` wählbar. |
| Lokale bildbasierte PDF-Rekonstruktion (hier unter `~/downloads/afd-gutachten-2026/`), Viewer-Bundle, Tesseract-Sprachmodelle, `.venv/` | **Nein** | Lokale Hilfsartefakte/Abhängigkeiten, nicht die veröffentlichte Quelle. |

**Wichtig:** `gitignore` verhindert neue Git-Einträge unter `local/`, ist aber keine Zugriffskontrolle für eine Datei, die einmal absichtlich eingecheckt wurde. Die öffentliche SQLite-Datei enthält die veröffentlichten Kurz-OCR-Ausschnitte; sie ist vollständig herunterladbar. Rechte und personenbezogene Inhalte sind damit nicht automatisch geklärt.

## Reproduzieren und fortsetzen

```bash
make download manifest ocr candidates   # lokale Bilder und Seitentexte -> lokaler Ankerbestand
.venv/bin/python scripts/index_ocr_candidates.py --count 100 --batch-id NEUE_INDEX_ID --exclude-local-reviews local/reviews
.venv/bin/python -m scripts.select_review_worklist --batch-id NEUE_PRUEF_ID --count 100 --part-size 10
make database test                       # SQLite aus den versionierten JSON-Dateien neu bauen und prüfen
```

Der OCR-Indexlauf setzt `local/candidates.jsonl` und das **gleiche** Seiteninventar voraus; ein frischer Clone enthält das lokale OCR **nicht**, kann aber `make database test` aus den bereits eingecheckten JSON-Eingaben ausführen. `make all` erzeugt lokale Artefakte und baut die vorhandene SQLite neu, **startet aber nicht automatisch einen neuen öffentlichen Kandidatenbatch**. Jede Batch-ID darf nur einmal vergeben werden. Die Option `--exclude-local-reviews` schließt frühere lokale Entwürfe **bereits beim Indexieren** aus. `scripts/select_review_worklist.py` wählt dann nur im Ledger vorhandene, noch `ocr_unverified` markierte IDs und schließt bereits protokollierte Entscheidungen sowie exakt passende ältere lokale Prüfentwürfe aus; je Bild werden Hash und lokale OCR-Datei geprüft. Aktuell stehen nur **zwei** IDs auf `ocr_unverified`; lokale Entwürfe dürfen nicht als öffentliche Freigabe gezählt werden. Eine Sichtprüfung am Anker schließt keine ganze Seite ab. Nach einem freigegebenen Bildabgleich sind Kandidatenstatus und Evidence-Eintrag **gemeinsam** zu ändern und zu testen. `docs/review-workflow.md` beschreibt die ältere, lokale Bildprüfungs-/Unteragentenstrecke; sie ist **nicht** die automatische Freigabe der OCR-Anker.

**Historische v2-Worklists und optionaler Sonderfall-Audit:** Die vorhandene Auswahl setzt `required_decision_schema_version=2`. `scripts/audit_individual_reviews.py` lehnt solche Ergebnisse mit älterem Protokoll und `evidence_ready` ohne bestätigte vollständige Zitatgrenzen, exakte Anfangs-/Endzeichenfolge oder lückenlose `quote_pages_checked` ab. Liegt die OCR-Belegzeile im ersten Seitenviertel oder kann sie nicht lokalisiert werden, verlangt der Audit zusätzlich die Vorseite als Zitat- oder Kontextprüfung (`neighbor_pages_checked`). `scripts/audit_review_batches.py` prüft referenzierte Seitenbilder und erlaubt zusammenhängende Blöcke über mehr als zwei Seiten. Diese Tools und die unabhängigen QC-Aufträge dokumentieren frühere Batches und können bei komplizierten Fällen helfen; **sie bilden kein neues Pflicht-Gate für jede klare Fast-Pass-Fundstelle**. Der ganze im Schriftsatz gedruckte, demselben Akteur/Beleg zugehörige Block und nötige Nachbarseiten müssen dennoch tatsächlich gelesen werden; weder ein Audit noch ein OCR-Teilstring beweist das. Getrennte Sprecherblöcke nicht verkleben, sondern einzeln zuordnen oder zurückstellen.

**Prüfgrenzen und Abschlussbilanz:** Die JSON-/SQLite-Trennung macht Freigaben nachvollziehbar, aber der Übergang vom OCR-Kandidaten zum Evidence-Eintrag und die vollständige seitenweise Abschlussprüfung benötigen noch manuelle Koordination. Die [zitatfreie Bilanz](../data/ocr_triage_closeout.json) hält **historische 455er-Ausgangsverdicts** und **heutige öffentliche Ledgerstatus derselben Auswahl** ausdrücklich getrennt: 188 Zitat-Leads, davon 166 öffentlich `image_reviewed`, 21 konkret gehalten und einer kein eigenständiges Druckzitat; 57 anfänglich offene Zuordnungen, daraus 15 Anker mit 22 neuen Fundstellen, eine bestehende Belegabdeckung, 21 ohne eigenständiges vollständiges Druckzitat und 20 Holds. Zusammen mit drei ursprünglichen Holds sind **44 konkrete Fälle blockiert**. Das ist keine Vollfreigabe der 455er-Auswahl und keine seitenweite Bilanz: 90 von 682 Seiten nur gesichtet (50 historische QC-Audits, 40 Single-Reads), 0 voll abgeschlossen, eine Bildfundstelle bereits **innerhalb** der 780. `citation_checked` widerlegt kein mögliches Zitat einer ungeprüften Originalquelle. Eine explizite Vollseiten-Queue mit Ankerentscheidungen, Dublettenkontrolle und dokumentierter Abschlussfreigabe ist weiterhin **nicht implementiert**. Weder 1.117 OCR-Anker noch 942 indexierte Verweise bezeichnen 1.117 Quellen oder den Bearbeitungsgrad des ganzen Schriftsatzes.

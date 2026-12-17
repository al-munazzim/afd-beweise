# Datenschema v2 und Facettensuche

**Ein Datensatz in `evidence` ist eine anhand des Schriftsatzbilds geprüfte Fundstelle, kein automatisch bewiesener Vorwurf.** Dieselbe Fundstelle kann mehrere Akteure, Themen, Quellen und Bildseiten haben. Die öffentliche SQLite-Datei wird aus den versionierten `data/*.json`-Dateien gebaut; OCR-Anker ohne freigegebenes Zitat werden mit ihrem jeweiligen Bearbeitungsstatus separat in `ocr_candidates` geführt. [Prozessmodell und Statusübergänge](process-model.md).

## Tabellen und Beziehungen

- `pages(page, source_url, sha256)`: Viewer-Bildfolge und Dateihash. Die Nummer ist die **Viewer-Seite**, nicht automatisch die gedruckte Seitenzählung.
- `evidence(id, quote, claim_in_filing, editorial_assessment, occurred_start, occurred_end, date_precision, date_basis, reviewer, notes)`: Zitat laut Schriftsatz, dessen Einordnung und optional unsere getrennte Einordnung. `date_basis=attributed_in_filing` bedeutet: Ereignisdatum nur nach der Behauptung des Schriftsatzes, nicht unabhängig bestätigt.
- `actors(id, kind, name, search_key)` mit `actor_aliases`: kanonische Person oder Organisation plus Suchnamen. `evidence_actors(evidence_id, actor_id, role)` legt pro Fundstelle die Rolle fest (`speaker`, `attributed_author`, `mentioned`, `publisher`). Ein bloß genannter Name ist nicht automatisch Urheber.
- `sources(id, type, platform, publisher_actor_id, title, identifier, url, archive_url, published_on, accessed_on, verification)`: **strukturierte Herkunft**. Typ (z. B. `social-post`), Plattform (z. B. Facebook), Herausgeber, Titel, Quellkennung, Original-/Archiv-URL, Publikations-/Abrufdatum und Stand der Primärquellenprüfung sind getrennte Facetten. Fehlende Angaben sind `NULL`, nicht erfundene Werte. `verification=filing_only` heißt: die Primärquelle wurde nicht selbst gesehen.
- `evidence_sources`: n:m-Verbindung zwischen Fundstellen und Quellen. Eine Quelle kann mehrere Fundstellen tragen; eine Fundstelle kann mehrere Quellen haben.
- `filing_citations(evidence_id, collection, collection_date, beleg_number, viewer_page)`: **eigener Nachweisweg innerhalb des Schriftsatzes**. Dessen Sammlungsdatum ist nicht das Ereignis- oder Abrufdatum.
- `topics` und `evidence_topics`: kontrollierte Themenlabels; keine freie KI-Klassifikation als geprüfte Tatsache.
- `evidence_pages`: n:m-Verbindung zur Bildseite; die Seiten-URL und der Hash bleiben verknüpft.
- `metadata`: Schema-Version, Schriftsatzdatum und Herkunft des Viewers.
- `ocr_candidates(id, viewer_page, beleg_number, ocr_excerpt, status, batch_id, rejection_reason, review_note, reviewed_on)`: öffentlich ausgewählte OCR-Verweisanker, **nicht** selbst Bildzitate. Status: `ocr_unverified` (noch nicht einzeln am Bild), `citation_checked` (Belegzeile gesehen, kein eigenständiges Zitat), `needs_adjudication` (Bild angesehen, Zuordnung offen), `image_reviewed` (als Evidence übernommen) oder `rejected` (begründet verworfen). Für die zwei Zwischenstatus sind Datum und Prüfhinweis Pflicht; die drei **nicht beförderten** Arten bleiben als verschieden markierte OCR-Navigation sichtbar. Für `image_reviewed` muss eine passende bildgeprüfte Belegreferenz existieren. Akteurs- und Zeitfacetten stammen ausschließlich aus `evidence`.
- `page_progress(page, ocr_anchor_count, indexed_ocr_count, image_checked_count, full_review_status)`: Zahlen aus OCR-Inventar, Kandidatenledger, Evidence-Seiten und ausdrücklich abgeschlossenen Seitenprüfungen. `not_reviewed` bedeutet nicht zwangsläufig gar keine geprüften Auszüge, sondern **keine vollständige** Seite. `complete` erfordert einen getrennten datierten Prüfvermerk; aktuell gibt es keinen.
- `page_discovery_scans(page, image_sha256, status, reviewer, reviewed_on, note)`: separater öffentlicher Sichtungsnachweis des bildbasierten Seitenpiloten; pro Viewer-Seite höchstens ein Datensatz, Bildhash wie `pages`, ausschließlich `image_sighted_for_anchor_discovery`. Der Build übernimmt `data/page_scans.json` (`schema_version: 1`, `scans`) ausschließlich bei exakter 1:1-Übereinstimmung von Seite und Bildhash mit `data/page_scan_pilot_20261217_audit.json` (`schema_version: 1`, `entries`). Pro Audit-Eintrag sind `page`, `image_sha256`, `first_pass_record_sha256`, `first_reviewer_handle`, `qc_record_sha256`, `qc_reviewer_handle` und `qc: "pass"` erforderlich; bei Korrektur zusätzlich `corrected_record_sha256`. SHA-256-Werte sind 64 kleingeschriebene Hexzeichen; Reviewer-Handles müssen verschieden, nicht leer und nicht generisch `QC` sein. `page_scans.reviewer` ist der QC-Handle; zusätzliche Audit-Felder, Dubletten oder verwaiste Datensätze blockieren den Build. Das öffentliche Audit enthält keine Zitate, Entdeckungen oder privaten Texte. Diese mechanische Attestierung kann die private Integration der tatsächlichen Erstpass-/QC-Dateien und einen unabhängigen Bildabgleich **nicht ersetzen**. Der öffentliche Vermerk erlaubt ausschließlich den festen, generischen Text `Seite zur Ankersuche am Bild gesichtet.` – keine privaten Zitate/OCR-Passagen. Eine Sichtung ändert **weder** OCR-Inventarzahlen **noch** `page_progress.full_review_status` und ist keine Zitatfreigabe. Seiten dürfen zugleich OCR-Anker und Sichtungen haben; die Gruppen sind nicht additiv. Entdeckte Seitenanker bleiben privat, bis Identität und quellspezifische Provenienz sowie der individuelle Bildabgleich geklärt sind; `page_reviews.json` bleibt die alleinige Eingabe für vollständige Seitenabschlüsse.
- `page_discovery_evidence(evidence_id, citation_page)`: abgeleitete Teilmenge von `evidence` mit FK zum Fundstellen-ID und zur gesichteten Zitatbeleg-Seite. Der optionale Input `data/page_discovery_242a_quote_audit.json` enthält nur Belegkennung, Kontextseiten, vier Manifest-Bildhashes, Voll-Eintrags-/Zitat-Hashes sowie **verschiedene** private Entscheidungs-, QC- und Freigabe-Dateihashes; keine privaten Texte. Der Build prüft Beleg 242a, Zitatseite 504, Zitatbelegseite 505, Überschrift 503, Folgeabschnitt 505/506, exakt referenzierte Eintrags- und Zitat-Hashes, `filing_only`, Scan/QC der Belegseite, fehlende OCR-Kollisionen und eindeutige IDs. Ohne Audit ist die Relation in Fixtures leer. Der öffentliche Hashbeleg kann die privaten Dateien nicht selbst bezeugen; `local/reviews/promote_page_discovery_242a.py` prüft diese vor dem Stage gegen festgelegte Dateihashes, reale WebPs und die öffentliche Baseline.

Die drei Zähleinheiten sind Fundstellen (Zitatblöcke), OCR-Anker (erkannte Belegverweise) und Dokumentseiten (Viewer-Bilder). Der OCR-Anker-Weg und die bildbasierte Seitensuche laufen parallel mit getrennten Nennern; weder Sichtungen noch neu entdeckte, noch ungeprüfte Bildanker sind zusätzliche rohe OCR-Treffer.

## Zeitsemantik

„**Nach 2023**“ heißt ab `2024-01-01`. Standardmäßig filtert die Website `sources.published_on` (Quellenveröffentlichung **laut Schriftsatz**); alternativ kann sie das **Vorgangsdatum** (`occurred_start`/`occurred_end`) verwenden. Beides unterscheidet sich vom Datum des Schriftsatzes (04.12.2026), der Materialsammlung und vom Abrufdatum. Bei einem Video ohne gesichertes Aufnahme-/Rededatum ist `occurred_start=NULL`, auch wenn das Veröffentlichungsdatum bekannt ist. Für ein ungenaues Ereignisjahr 2024: `2024-01-01` bis `2024-12-31`, `date_precision=year`. Eine Vorgangs-Bereichssuche nutzt Überlappung (`occurred_end >= :ab` und `occurred_start <= :bis`). Undatierte Quellen fallen bei gesetztem Quellenzeitraum heraus. Unsichere Quellenangaben bleiben `attributed_in_filing`/`filing_only`.

## Beispielabfragen

```sql
-- Alles, was einem Akteur zugeordnet ist (Rolle bei Bedarf zusätzlich filtern)
SELECT e.id, e.quote, ea.role, a.name
FROM evidence e JOIN evidence_actors ea ON ea.evidence_id=e.id
JOIN actors a ON a.id=ea.actor_id
WHERE a.id = :actor_id;

-- Nach 2023 veröffentlicht: Facebook-Posts mit Herausgeber als Facette
SELECT e.id, s.published_on, s.title, p.name AS publisher
FROM evidence e JOIN evidence_sources es ON es.evidence_id=e.id
JOIN sources s ON s.id=es.source_id
LEFT JOIN actors p ON p.id=s.publisher_actor_id
WHERE s.published_on >= '2024-01-01'
  AND s.type = 'social-post' AND s.platform = 'Facebook';

-- Quellentyp-Facettenzählung ohne doppelte Fundstellen durch mehrere Quellen
SELECT s.type, COUNT(DISTINCT es.evidence_id) AS fundstellen
FROM sources s JOIN evidence_sources es ON es.source_id=s.id
GROUP BY s.type ORDER BY fundstellen DESC;
```

Die Website kombiniert Facetten mit **UND**; alle ausgewählten Herkunftsfilter müssen auf **dieselbe Quelle** passen. Suchtext wird über Zitat, Schriftsatzbehauptung, Akteurnamen/Aliase, Quellentitel und exakte Belegnummern mit **ODER** kombiniert. Eine Eingabe wie `Beleg 74` oder `Beleg Nr. 74` findet die nummerierte Fundstelle beziehungsweise einen noch offenen OCR-Belegverweis; eine bloße Zahl sucht zusätzlich wie bisher im OCR-Ausschnitt und nach Viewer-Seite. SQL-Parameter werden gebunden, nicht in Abfragen hineinkopiert. Im aktuellen Stand liefern die Akteurfilter „Weidel“ drei und „Kreisverband Stendal“ eine Fundstelle. Die Quellenveröffentlichung ab 2024 liefert 172 von 228 bildgeprüften Fundstellen; Facebook + `social-post` + ab 2024 liefert 55. Bei mehreren Quellen pro Fundstelle wird das Ergebnis nur einmal gezählt. Der Browser lädt die öffentliche DB vollständig herunter; die DB ist lesend, Änderungen erfolgen durch einen neuen versionierten Build.

## Prüfsatz

Aktuell sind **228** Fundstellen am Schriftsatzbild geprüft (14 ursprüngliche, sieben aus dem ersten Zehner-Pilot, acht und 23 aus zwei 30er-Batches, 73 aus dem früheren 100er-Batch, sechs aus dem v2-Zehner-Pilot, 74 aus dem neuen 100er-Batch und 23 zusätzlich getrennt gedruckte wörtliche Phrasen/Blöcke zu bereits geprüften Belegen). Die 191 beförderten Kandidaten bleiben mit `image_reviewed` im OCR-Ledger, damit sie nicht nochmals als neu gelten. Weitere 45 Verweise sind nur als Belegstelle bildgeprüft, 43 erfordern Zuordnungsentscheidung, einer wurde wegen falscher OCR-Belegnummer verworfen und zehn haben noch keinen eigenen Bildabgleich. Die 228 Fundstellen verweisen auf **200 unterschiedliche strukturierte Quellen**; getrennte Zitatblöcke können dieselbe Video-, Programm- oder Postquelle teilen, ohne dadurch unabhängige Quellen zu werden. Die Bildhashes verknüpfen die Viewer-Seiten mit lokalem Prüfmaterial; öffentlich sichtbare Links zeigen auf den NIUS-Viewer. `reviewed` belegt lediglich den Abgleich **mit dem Seitenbild des Schriftsatzes**. Originalposts und -videos wurden nicht unabhängig abgerufen oder authentifiziert; die Einordnung des Schriftsatzes ist keine eigene Bewertung.

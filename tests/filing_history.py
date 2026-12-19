"""Restore historical snapshots for filing audits."""
import json
from pathlib import Path


_RELEASE = Path(__file__).resolve().parents[1] / 'data/filing_recheck_271.json'
_PREVIOUS = {r['candidate_id']: r['previous_status']
             for r in json.loads(_RELEASE.read_text())['entries']}
_SHORT_NO_QUOTE = {'page-098-ref-96-01', 'page-175-ref-136-01', 'page-307-ref-366-01',
                   'page-617-ref-535-03', 'page-173-ref-50-02', 'page-230-ref-46-03'}


DISCOVERY = json.loads(_RELEASE.with_name('discovery_release.json').read_text())
DISCOVERY_ANCHORS = set(DISCOVERY['new_anchors'])
DISCOVERY_FINDINGS = {r['entry_id'] for r in DISCOVERY['entries']}
PILOT_ROWS = json.loads(_RELEASE.with_name('short_pilot.json').read_text())['entries']
PILOT_ANCHORS = {r['candidate_id'] for r in PILOT_ROWS if r['new_anchor']}
PILOT_FINDINGS = {r['evidence_id'] for r in PILOT_ROWS if r['new_finding']}


def before_pilot_candidates(rows):
    return [dict(row) for row in rows if row['id'] not in (PILOT_ANCHORS | DISCOVERY_ANCHORS)]


def before_pilot_evidence(rows):
    restored = [dict(row) for row in rows if row['id'] not in (PILOT_FINDINGS | DISCOVERY_FINDINGS)]
    # The repeated citation on S. 508 extended an existing finding at be86c5f.
    for row in restored:
        if row['id'] == 'filing-p289-b103':
            row['page_refs'] = [289]
            row['filing_citations'] = row['filing_citations'][:-1]
            row['notes'] = row['notes'].partition(' S. 508 druckt')[0]
    return restored


def before_recheck_candidates(rows):
    restored = before_pilot_candidates(rows)
    for row in restored:
        cid = row['id']
        if cid not in _PREVIOUS:
            continue
        status = row['status'] = _PREVIOUS[cid]
        if status == 'ocr_unverified':
            row.pop('reviewed_on')
            row.pop('review_note')
            continue
        if cid in ('page-567-ref-182-03', 'page-208-ref-17-04'):
            row.pop('distinct_from')
        if cid == 'page-360-ref-357-01':
            row['beleg_number'] = '357'
        batch = row['batch_id']
        if row.get('reviewed_on') is None:
            early = batch.startswith('ocr-pilot-') or batch == 'ocr-batch-005-pilot10'
            row['reviewed_on'] = '2026-12-15' if early else '2026-12-16'
        if cid in _SHORT_NO_QUOTE:
            note = 'Schriftsatz-Bildprüfung: An dieser Belegstelle kein eigenständiges vollständiges Druckzitat; nur Paraphrase, eingebettete Fragmente oder wiederholte Belegzeile. Ob die Originalquelle ein Zitat enthält, ist gesondert zu prüfen.'
        elif cid == 'page-353-ref-260-02':
            note = 'Am Seitenbild geprüft; an diesem Beleg kein eigenständiges vollständiges Druckzitat. Originalquelle nicht unabhängig geprüft.'
        elif batch == 'ocr-index-009-250':
            note = ('Am Seitenbild geprüft; Zuordnung oder Freigabe offen.' if status == 'needs_adjudication'
                    else 'Am Seitenbild geprüfte Belegzeile; kein eigenständiges Zitat freigegeben.')
        else:
            note = ('Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.'
                    if status == 'needs_adjudication' else
                    'Am Seitenbild geprüfte Belegzeile; kein freigegebener vollständiger Zitatblock. Originalquelle nicht unabhängig geprüft.')
        row['review_note'] = note
    return restored


# Added page and original citation count. The recheck appended citations but sorted pages.
_EXTENSIONS = {
    'jean-pascal-hohm-youtube-2026-02-26-abschiebeflieger': (245, 1),
    'filing-p268-b401': (101, 1),
    'filing-p483-b182': (567, 1),
    'filing-p593-b765': (370, 1),
    'filing-p567-b196': (483, 1),
    'filing-p185-b6': (220, 2),
    'filing-p174-b136': (175, 2),
}


def before_recheck_evidence(rows):
    restored = before_pilot_evidence(rows)
    for row in restored:
        eid = row['id']
        if eid not in _EXTENSIONS:
            continue
        page, count = _EXTENSIONS[eid]
        row['page_refs'] = [p for p in row['page_refs'] if p != page]
        row['filing_citations'] = row['filing_citations'][:count]
        if eid in ('jean-pascal-hohm-youtube-2026-02-26-abschiebeflieger', 'filing-p185-b6'):
            row['actors'] = row['actors'][:-1]
            row['sources'] = row['sources'][:-1]
        if eid == 'jean-pascal-hohm-youtube-2026-02-26-abschiebeflieger':
            row['quote'] = row['quote'][row['quote'].index('Wenn die zehntausenden Abschiebeflieger'):]
            row['notes'] = 'Vollständiger diesem Beleg zugeordneter Zitatblock laut Schriftsatz auf Bildseite(n) 57; Belegzeile auf Bildseite 57 geprüft. Einführung und Attribution auf Bildseite 56, Wortlaut und Beleg 146 auf Bildseite 57 geprüft. Daneben Beleg 154 (Joachim Paul, Facebook) als weitere Quelle derselben Passage; keine Zuschreibung des Zitats an Paul. Originalvideo nicht unabhängig geprüft; Veröffentlichungsdatum des YouTube-Videos ist nicht Rededatum.'
        elif eid == 'filing-p174-b136':
            row['notes'] = 'Abgegrenzter erster Redeblock S. 174 ab 5:54:20, Video- und Transkriptbeleg dort geprüft; separate Fragmente und wiederholte Belegzeilen S. 175 nicht angehängt. Originalvideo, Transkript und Sprecheridentität nicht unabhängig geprüft. Dieselbe Rede ist auf S. 174 zusätzlich mit Beleg 137 (Transkript desselben Videos) nachgewiesen; keine zweite Aussage.'
        elif eid in ('filing-p268-b401', 'filing-p185-b6'):
            row['notes'] = row['notes'][:320 if eid == 'filing-p268-b401' else 321]
    return restored

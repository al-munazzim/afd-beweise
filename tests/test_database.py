import hashlib
import copy
from contextlib import closing
import json
from filing_history import PILOT_FINDINGS, PILOT_ROWS, before_pilot_candidates, before_pilot_evidence
from collections import Counter
from pathlib import Path
import sqlite3
import unittest

from scripts.build_database import populate
from scripts.extract_candidates import candidates_for_page
from short_release_baseline import SHORT_RELEASE_BASELINE
from wave2_baseline import WAVE2_BASELINE, before_wave2

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / 'data/pages.json').read_text(encoding='utf-8'))


def historical_entry(entry):
    old = copy.deepcopy(entry)
    if old['id'] == 'filing-p174-b136':
        old['filing_citations'] = [c for c in old['filing_citations'] if c['beleg_number'] == '136']
        old['notes'] = 'Abgegrenzter erster Redeblock S. 174 ab 5:54:20, Video- und Transkriptbeleg dort geprüft; separate Fragmente und wiederholte Belegzeilen S. 175 nicht angehängt. Originalvideo, Transkript und Sprecheridentität nicht unabhängig geprüft.'
    if old['id'] == 'filing-p147-b234':
        old['quote'] = 'Das Altparteienkartell verfolgt gleichermaßen eine Politik der Deutschlandabschaffung. Am Ende gibt es kein deutsches Volk, die Wirtschaft ist ruiniert und die Gesellschaft fragmentiert in gegensätzlichen Interessensgruppen. Gegen Deutschlands Untergang gibt es eine Alternative. Nur eine.'
        old['page_refs'] = [147]
        old['filing_citations'] = [c for c in old['filing_citations'] if c['viewer_page'] == 147]
        old['notes'] = 'Vollständiger abgegrenzter Block und Belegzeile S. 147 bildlich geprüft; Originalpost und Urheberschaft nicht unabhängig geprüft.'
    if old['id'] == 'filing-p203-b29':
        assert old['actors'][0]['id'] == old['sources'][0]['publisher_actor_id'] == 'christopher-droessler'
        old['actors'][0]['id'] = old['sources'][0]['publisher_actor_id'] = 'christopher-drossler'
    return old


def historical_entries(entries):
    """Reconstruct the actor ID as frozen by earlier release digests."""
    old = copy.deepcopy(entries)
    old = [historical_entry(e) for e in old]
    return old


HISTORICAL_FINAL_CANDIDATES = {'page-178-ref-11-01': {'status': 'citation_checked', 'review_note': 'Am Seitenbild geprüfte Belegzeile; kein freigegebener vollständiger Zitatblock. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-15'}, 'page-316-ref-392-01': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-15'}, 'page-367-ref-300-01': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-16'}, 'page-447-ref-471-01': {'status': 'citation_checked', 'review_note': 'Am Seitenbild geprüfte Belegzeile; kein freigegebener vollständiger Zitatblock. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-16'}, 'page-527-ref-234-01': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-16'}, 'page-560-ref-211-01': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-16'}, 'page-447-ref-471-02': {'status': 'citation_checked', 'review_note': 'Am Seitenbild geprüfte Belegzeile; kein freigegebener vollständiger Zitatblock. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-16'}, 'page-610-ref-697-01': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-16'}}

ADJUDICATION_BASELINE = {'page-104-ref-111-01': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-15'}, 'page-439-ref-436-01': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.', 'reviewed_on': '2026-12-16'}, 'page-099-ref-98-01': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung oder Freigabe offen.', 'reviewed_on': '2026-12-16'}, 'page-252-ref-170-03': {'status': 'needs_adjudication', 'review_note': 'Am Seitenbild geprüft; Zuordnung oder Freigabe offen.', 'reviewed_on': '2026-12-16'}}
ADJUDICATION_IDS = set(ADJUDICATION_BASELINE)
HOLD_RESCUE_BASELINE = {
    'page-457-ref-149-01': {'status': 'needs_adjudication', 'reviewed_on': '2026-12-16',
        'review_note': 'Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.'},
    'page-566-ref-814-01': {'status': 'needs_adjudication', 'reviewed_on': '2026-12-16',
        'review_note': 'Am Seitenbild geprüft; Zuordnung, Zitatgrenze oder Quellenmetadaten bleiben in kuratierter Prüfung. Originalquelle nicht unabhängig geprüft.'},
}
HOLD_RESCUE_IDS = set(HOLD_RESCUE_BASELINE)

def historical_candidates(entries):
    old = copy.deepcopy(entries)
    # Reconstruct the frozen pre-adjudication candidate snapshot for prior release digests.
    for c in old:
        c.update(WAVE2_BASELINE.get(c['id'], {}))
        if c['id'] in SHORT_RELEASE_BASELINE:
            c.update(SHORT_RELEASE_BASELINE[c['id']])
        if c['id'] in ADJUDICATION_BASELINE:
            c.update(ADJUDICATION_BASELINE[c['id']])
    for c in old:
        if c["id"] in HISTORICAL_FINAL_CANDIDATES:
            c.update(HISTORICAL_FINAL_CANDIDATES[c["id"]])
        # These two rows were holds at every earlier release; reconstruct the old metadata.
        c.update(HOLD_RESCUE_BASELINE.get(c['id'], {}))
    return old


def historical_status(candidate_id, active_status):
    return SHORT_RELEASE_BASELINE.get(candidate_id, WAVE2_BASELINE.get(candidate_id, {})).get('status', active_status)


class DatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Undo only the 271 recheck before applying older release-specific rollbacks.
        cls.baseline = json.loads(Path(__file__).with_name('recheck_baseline.json').read_text())
        cls.recheck = json.loads((ROOT / 'data/filing_recheck_271.json').read_text())
        evidence = json.loads((ROOT / 'data/evidence.json').read_text())
        candidates = json.loads((ROOT / 'data/ocr_candidates.json').read_text())
        cls.pre_evidence = evidence['entries'] = before_pilot_evidence(evidence['entries'])[:780]
        for entry in cls.pre_evidence:
            entry.update(cls.baseline['evidence'].get(entry['id'], {}))
        cls.pre_candidates = candidates['entries'] = before_pilot_candidates(candidates['entries'])
        ledger = {c['id']: c for c in cls.pre_candidates}
        for group in cls.baseline['candidates']:
            for cid in group['ids']:
                row = ledger[cid]
                row.update(group['fields'])
                row.pop('distinct_from', None)
                if row['status'] == 'ocr_unverified':
                    del row['review_note'], row['reviewed_on']
        ledger['page-360-ref-357-01']['beleg_number'] = '357'
        cls.pre_db = sqlite3.connect(':memory:')
        cls.addClassCleanup(cls.pre_db.close)
        populate(cls.pre_db, MANIFEST, evidence, candidates,
                 json.loads((ROOT / 'data/ocr_inventory.json').read_text()),
                 page_scans=json.loads((ROOT / 'data/page_scans.json').read_text()),
                 page_scan_audit=json.loads((ROOT / 'data/page_scan_pilot_20261217_audit.json').read_text()),
                 page_discovery_audit=json.loads((ROOT / 'data/page_discovery_242a_quote_audit.json').read_text()))

    def test_short_pilot_mapping(self):
        expected = {
            'page-160-ref-41-03': (191, 'filing-p160-b41'),
            'page-434-ref-419-01': (670, 'filing-p434-b419'),
            'page-218-ref-173-04': (308, 'filing-p218-b173'),
            'page-229-ref-53-02': (337, 'filing-p229-b53'),
            'page-430-ref-141-03': (664, 'filing-p430-b141-graphic'),
            'page-459-ref-447-03': (719, 'filing-p459-b447'),
            'page-496-ref-238-01': (734, 'filing-p496-b238-graphic'),
            'page-508-ref-103-02': (747, 'filing-p289-b103'),
            'page-615-ref-747-05': (980, 'filing-p615-b747'),
            'page-618-ref-623-03': (991, 'filing-p618-b623'),
        }
        self.assertCountEqual(PILOT_ROWS, [
            dict(candidate_id=cid, raw_ordinal=ordinal, evidence_id=eid,
                 new_anchor=cid not in {'page-430-ref-141-03', 'page-496-ref-238-01'},
                 new_finding=eid != 'filing-p289-b103')
            for cid, (ordinal, eid) in expected.items()])
        data = ROOT / 'data'
        entries = {e['id']: e for e in json.loads((data / 'evidence.json').read_text())['entries']}
        ledger = {c['id']: c for c in json.loads((data / 'ocr_candidates.json').read_text())['entries']}
        self.assertEqual((len(entries), len(ledger)), (1039, 1043))
        repeated = entries['filing-p289-b103']
        self.assertEqual(repeated['page_refs'], [289, 508])
        self.assertIn(' S. 508 druckt', repeated['notes'])
        with closing(sqlite3.connect(f'file:{data / "afd.sqlite"}?mode=ro', uri=True)) as db:
            for cid, (_, eid) in expected.items():
                with self.subTest(candidate=cid):
                    anchor = ledger[cid]
                    self.assertEqual(anchor['status'], 'image_reviewed')
                    pair = anchor['viewer_page'], anchor['beleg_number']
                    self.assertIn(pair[0], entries[eid]['page_refs'])
                    self.assertIn(pair, [(c['viewer_page'], c['beleg_number'])
                                         for c in entries[eid]['filing_citations']])
                    self.assertEqual(db.execute("""SELECT a.viewer_page, a.beleg_number
                        FROM ocr_candidates a JOIN filing_citations f USING (viewer_page, beleg_number)
                        WHERE a.id=? AND f.evidence_id=? AND a.status='image_reviewed'""",
                        (cid, eid)).fetchall(), [pair])

    def test_recheck_baseline_and_current_export(self):
        self.assertEqual(self.recheck['baseline'], self.baseline['baseline'])
        for key, rows in [('evidence', self.pre_evidence), ('candidates', self.pre_candidates)]:
            canonical = json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
            self.assertEqual(hashlib.sha256(canonical.encode()).hexdigest(), self.baseline[key + '_sha256'])
        previous = {c['id']: c['status'] for c in self.pre_candidates
                    if c['status'] not in ('image_reviewed', 'rejected')}
        rows = self.recheck['entries']
        self.assertEqual(len(rows), 271)
        self.assertEqual({r['candidate_id']: r['previous_status'] for r in rows}, previous)
        self.assertEqual(Counter(r['decision'] for r in rows), {
            'new_findings': 46, 'already_covered': 10, 'hold': 17, 'not_quote_in_filing': 198})
        ledger = {c['id']: c for c in json.loads((ROOT / 'data/ocr_candidates.json').read_text())['entries']}
        evidence = {e['id']: e for e in json.loads((ROOT / 'data/evidence.json').read_text())['entries']}
        old_ids = {e['id'] for e in self.pre_evidence}
        self.assertEqual(sum(ledger[cid]['status'] == 'image_reviewed' for cid in previous), 56)
        self.assertFalse(any(c['status'] == 'ocr_unverified' for c in ledger.values()))
        with closing(sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True)) as db:
            self.assertEqual(dict(db.execute('SELECT id,quote FROM evidence')),
                             {eid: e['quote'] for eid, e in evidence.items()})
            self.assertEqual(set(db.execute('SELECT id,status,review_note,reviewed_on FROM ocr_candidates')),
                             {(cid, c['status'], c.get('review_note'), c.get('reviewed_on'))
                              for cid, c in ledger.items()})
        for row in rows:
            c = ledger[row['candidate_id']]
            decision = row['decision']
            expected = {'hold': 'needs_adjudication', 'not_quote_in_filing': 'citation_checked'}
            self.assertEqual(c['status'], expected.get(decision, 'image_reviewed'), c['id'])
            self.assertEqual(bool(row['entry_ids']), c['status'] == 'image_reviewed')
            for eid in row['entry_ids']:
                if decision == 'new_findings':
                    self.assertNotIn(eid, old_ids)
                self.assertIn((c['viewer_page'], c['beleg_number']),
                              {(f['viewer_page'], f['beleg_number']) for f in evidence[eid]['filing_citations']})
                self.assertTrue(all(src['verification'] == 'filing_only' for src in evidence[eid]['sources']))

    def test_final_adjudication_exact_eleven_entries_and_unchanged_hold(self):
        release = json.loads((ROOT / 'data/adjudication_final_wave1.json').read_text())
        evidence = self.pre_evidence
        candidates = self.pre_candidates
        rows = release['entries']
        ids = [eid for row in rows for eid in row['entry_ids']]
        self.assertEqual([row['candidate_id'] for row in rows],
                         ['page-439-ref-436-01', 'page-099-ref-98-01',
                          'page-104-ref-111-01', 'page-252-ref-170-03'])
        self.assertEqual([len(row['entry_ids']) for row in rows], [2, 4, 2, 3])
        self.assertEqual((len(ids), len(set(ids))), (11, 11))
        self.assertEqual(ids, [e['id'] for e in evidence[721:732]])
        self.assertEqual(release['holds'][0]['candidate_id'], 'page-574-ref-189-01')
        self.assertEqual(len(release['holds']), 1)
        prior = copy.deepcopy(evidence[:721])
        b136_position = next(i for i, entry in enumerate(prior) if entry['id'] == 'filing-p174-b136')
        prior[b136_position] = historical_entry(prior[b136_position])
        self.assertEqual(hashlib.sha256(json.dumps(prior, sort_keys=True,
                         ensure_ascii=False, separators=(',', ':')).encode()).hexdigest(),
                         '31d7d29c0e492b2add2e5c11f21609d4acfab14d99203285975123baec374339')
        by_id = {c['id']: c for c in candidates}
        unchanged = copy.deepcopy([c for c in candidates if c['id'] not in self.adjudication_ids() | {'page-429-ref-406-01', 'page-674-ref-355-02'}])
        for candidate in unchanged:
            candidate.update(WAVE2_BASELINE.get(candidate['id'], {}))
            if candidate['id'] in SHORT_RELEASE_BASELINE:
                candidate.update(SHORT_RELEASE_BASELINE[candidate['id']])
            candidate.update(HOLD_RESCUE_BASELINE.get(candidate['id'], {}))
        self.assertEqual(len(unchanged), 936)
        self.assertEqual(hashlib.sha256(json.dumps(unchanged, sort_keys=True,
                         ensure_ascii=False, separators=(',', ':')).encode()).hexdigest(),
                         '30271992493a42dc2b8683918da113d4375b38b8db277785009a7b24d8983d20')
        self.assertEqual(by_id['page-574-ref-189-01']['status'], 'needs_adjudication')
        self.assertTrue(all(s['verification'] == 'filing_only'
                            for e in evidence[721:732] for s in e['sources']))
        self.assertNotIn('"quote"', json.dumps(release))
        self.assertNotIn('local/', json.dumps(release))
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            for row in rows:
                self.assertEqual((by_id[row['candidate_id']]['status'],
                                  by_id[row['candidate_id']]['review_note'],
                                  by_id[row['candidate_id']]['reviewed_on']),
                                 ('image_reviewed', None, None))
                self.assertEqual(db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                                            (row['candidate_id'],)).fetchone(),
                                 ('image_reviewed', None, None))
            for entry in evidence[721:732]:
                self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?',
                                            (entry['id'],)).fetchone(), (entry['quote'],))

    @staticmethod
    def wave3_ids():
        return {r['candidate_id'] for r in json.loads((ROOT / 'data/fast_quote_wave3.json').read_text())['entries']}

    @staticmethod
    def wave4_ids():
        return {r['candidate_id'] for r in json.loads((ROOT / 'data/fast_quote_wave4.json').read_text())['entries']}

    @staticmethod
    def wave5_ids():
        return {r['candidate_id'] for r in json.loads((ROOT / 'data/fast_quote_wave5.json').read_text())['entries']}

    @staticmethod
    def wave6_ids():
        return {r['candidate_id'] for r in json.loads((ROOT / 'data/fast_quote_wave6.json').read_text())['entries']}

    @staticmethod
    def wave7_ids():
        return {r['candidate_id'] for r in json.loads((ROOT / 'data/fast_quote_wave7.json').read_text())['entries']}

    @staticmethod
    def wave8_ids():
        return {r['candidate_id'] for r in json.loads(
            (ROOT / 'data/fast_quote_wave8.json').read_text())['entries']}

    @staticmethod
    def wave10_ids():
        return {r['candidate_id'] for r in json.loads(
            (ROOT / 'data/fast_quote_wave10.json').read_text())['entries']}

    @staticmethod
    def wave11_ids():
        return {r['candidate_id'] for r in json.loads(
            (ROOT / 'data/fast_quote_wave11.json').read_text())['entries']}

    @staticmethod
    def final_ids():
        return {r['candidate_id'] for r in json.loads(
            (ROOT / 'data/final_quote_leads_release.json').read_text())['entries']}

    @staticmethod
    def adjudication_ids():
        return {r['candidate_id'] for r in json.loads(
            (ROOT / 'data/adjudication_final_wave1.json').read_text())['entries']}

    @staticmethod
    def multiquote_ids():
        return {r['candidate_id'] for name in ('multiquote_pilot_release.json', 'multiquote_wave9_release.json')
                for r in json.loads((ROOT / 'data' / name).read_text())['entries']}

    def test_final_sweep_nine_new_findings_one_existing_citation(self):
        release = json.loads((ROOT / 'data/final_quote_leads_release.json').read_text())
        entries = self.pre_evidence
        candidates = {c['id']: c for c in self.pre_candidates}
        mapped = release['entries']
        new_ids = [eid for row in mapped if row['disposition'] == 'new_findings'
                   for eid in row['entry_ids']]
        self.assertEqual((len(mapped), len(new_ids), len(set(new_ids)), len(release['holds']),
                          len(release['not_quote'])), (8, 9, 9, 23, 1))
        self.assertEqual(new_ids, [e['id'] for e in entries[712:721]])
        self.assertEqual({row['candidate_id'] for row in mapped}, self.final_ids())
        self.assertEqual(release['merged_correction']['entry_id'], 'filing-p147-b234')
        self.assertEqual(next(row['entry_ids'] for row in mapped
                              if row['candidate_id'] == 'page-527-ref-234-01'),
                         ['filing-p147-b234'])
        self.assertNotIn('filing-p527-b234-afd-bremen-extended', {e['id'] for e in entries})
        old = next(e for e in entries if e['id'] == 'filing-p147-b234')
        self.assertEqual(old['page_refs'], [147, 527])
        self.assertEqual([(c['viewer_page'], c['beleg_number']) for c in old['filing_citations']],
                         [(147, '234'), (527, '234')])
        self.assertTrue(old['quote'].startswith('Ob demografisch, wirtschaftlich, gesellschaftlich:'))
        self.assertTrue(old['quote'].endswith(historical_entry(old)['quote']))
        self.assertEqual({s['id'] for s in old['sources']}, {'afd-bremen-facebook-2025-10-30'})
        self.assertNotIn('local/', json.dumps(release))
        self.assertNotIn('"quote"', json.dumps(release))
        self.assertTrue(all(candidates[row['candidate_id']]['status'] == 'image_reviewed'
                            for row in mapped))
        self.assertTrue(all(candidates[row['candidate_id']]['status'] != 'image_reviewed'
                            for row in release['holds'] + release['not_quote']
                            if row['candidate_id'] not in HOLD_RESCUE_IDS))
        self.assertTrue(all(s['verification'] == 'filing_only'
                            for e in entries[712:721] for s in e['sources']))
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 1039)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM filing_citations WHERE evidence_id=?',
                                        (old['id'],)).fetchone()[0], 2)
            self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?',
                                        (old['id'],)).fetchone()[0], old['quote'])

    def test_wave11_exact_30_distinct_findings_and_actor_id_correction(self):
        release = json.loads((ROOT / 'data/fast_quote_wave11.json').read_text())
        evidence = self.pre_evidence
        candidates = self.pre_candidates
        rows = release['entries']
        ids = [eid for row in rows for eid in row['entry_ids']]
        self.assertEqual((len(rows), len({r['candidate_id'] for r in rows}), len(ids), len(set(ids))),
                         (11, 11, 30, 30))
        self.assertEqual(ids, [e['id'] for e in evidence[682:712]])
        self.assertEqual(release['original_source_verification'], 'filing_only')
        self.assertNotIn('local/', json.dumps(release))
        self.assertNotIn('"quote"', json.dumps(release))
        self.assertEqual(release['actor_id_correction'],
                         {'entry_id': 'filing-p203-b29', 'old_id': 'christopher-drossler',
                          'new_id': 'christopher-droessler'})
        corrected = next(e for e in evidence if e['id'] == 'filing-p203-b29')
        self.assertEqual((corrected['actors'][0]['id'], corrected['sources'][0]['publisher_actor_id']),
                         ('christopher-droessler', 'christopher-droessler'))
        self.assertEqual(next(e for e in evidence if e['id'] == 'filing-p203-b6')['reviewer'],
                         'Schriftsatzbild geprüft')
        hoefner = next(r for r in rows if r['candidate_id'] == 'page-404-ref-224-01')
        self.assertEqual(len(hoefner['entry_ids']), 16)
        self.assertTrue(all(s['published_on'] is None and s['platform'] is None
                            for e in evidence[682:] if e['id'] in hoefner['entry_ids'] for s in e['sources']))
        phrase = next(e for e in evidence[682:] if e['id'] == hoefner['entry_ids'][0])
        older = next(e for e in evidence if e['id'] == 'filing-p198-b46')
        self.assertEqual(phrase['quote'], older['quote'])
        self.assertNotEqual(phrase['actors'][0]['id'], older['actors'][0]['id'])
        self.assertNotEqual(phrase['sources'][0]['id'], older['sources'][0]['id'])
        by_id = {c['id']: c for c in candidates}
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            for row in rows:
                candidate = by_id[row['candidate_id']]
                self.assertEqual((candidate['status'], candidate.get('review_note'), candidate.get('reviewed_on')),
                                 ('image_reviewed', None, None))
                self.assertEqual(db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                                            (row['candidate_id'],)).fetchone(), ('image_reviewed', None, None))
                for eid in row['entry_ids']:
                    entry = next(e for e in evidence[682:] if e['id'] == eid)
                    self.assertTrue(all(s['verification'] == 'filing_only' for s in entry['sources']))
                    self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?', (eid,)).fetchone(),
                                     (entry['quote'],))

    def test_wave10_exact_16_findings_11_promotions_and_hold(self):
        release = json.loads((ROOT / 'data/fast_quote_wave10.json').read_text())
        evidence = self.pre_evidence
        candidates = self.pre_candidates
        rows = release['entries']
        promoted = {row['candidate_id'] for row in rows}
        ids = [eid for row in rows for eid in row['entry_ids'] if row.get('disposition') != 'already_covered']
        canonical = lambda obj: hashlib.sha256(json.dumps(
            obj, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
        self.assertEqual((len(rows), len(promoted), len(ids), len(set(ids))), (11, 11, 16, 16))
        self.assertEqual(ids, [e['id'] for e in evidence[666:682]])
        self.assertEqual(canonical(historical_entries(evidence[:666])),
                         '82e83f9539bfc20a7b00b6eb227aa7067d4716569600eb01a6c168b256a736b3')
        unchanged = [before_wave2(c) for c in candidates if c['id'] not in promoted | self.wave11_ids() | {'page-429-ref-406-01', 'page-674-ref-355-02'}]
        self.assertEqual((len(unchanged), canonical(historical_candidates(unchanged))),
                         (918, 'c80e02be7acb4c846cce863c6220b8a7396c91bc98c9e3598427feb7011c3662'))
        self.assertEqual(release['original_source_verification'], 'filing_only')
        self.assertNotIn('local/', json.dumps(release))
        self.assertNotIn('"quote"', json.dumps(release))
        self.assertEqual(release['holds'],
                         [{'candidate_id': 'page-353-ref-345-03', 'category': 'Zuschreibung ungeklärt; keine Freigabe'}])
        covered = next(row for row in rows if row['candidate_id'] == 'page-512-ref-201-03')
        self.assertEqual((covered['disposition'], covered['entry_ids']),
                         ('already_covered', ['filing-p512-b691-b201']))
        merged = next(e for e in evidence if e['id'] == 'filing-p512-b691-b201')
        self.assertEqual({(c['viewer_page'], c['beleg_number']) for c in merged['filing_citations']},
                         {(512, '691'), (512, '201')})
        old = next(e for e in evidence[:666] if e['id'] == 'afd-bayern-landtagswahlprogramm-2023-heimat-separate-12')
        six = [e for e in evidence[666:] if e['id'].startswith('filing-p426-b228-program-')]
        self.assertEqual(len(six), 6)
        self.assertEqual({s['id'] for e in six for s in e['sources']},
                         {'afd-bayern-landtagswahlprogramm-2023'})
        self.assertEqual([c['beleg_number'] for c in old['filing_citations']], ['121'])
        self.assertNotEqual(old['quote'], six[0]['quote'])
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            for row in rows:
                self.assertEqual(db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                                            (row['candidate_id'],)).fetchone(), ('image_reviewed', None, None))
                for eid in row['entry_ids']:
                    entry = next(e for e in evidence[666:682] if e['id'] == eid)
                    self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?', (eid,)).fetchone(),
                                     (entry['quote'],))
                    self.assertTrue(all(source['verification'] == 'filing_only' for source in entry['sources']))
            self.assertEqual(self.pre_db.execute('SELECT status FROM ocr_candidates WHERE id=?',
                                        ('page-353-ref-345-03',)).fetchone(), ('citation_checked',))

    def test_multiquote_pilot_maps_six_anchors_to_fourteen_distinct_findings(self):
        release = json.loads((ROOT / 'data/multiquote_pilot_release.json').read_text())
        entries = self.pre_evidence
        candidates = {c['id']: c for c in self.pre_candidates}
        rows = release['entries']
        self.assertEqual(len(entries), 780)
        self.assertEqual(len(rows), 6)
        self.assertEqual([len(r['entry_ids']) for r in rows], [2, 2, 2, 2, 3, 3])
        ids = [eid for row in rows for eid in row['entry_ids']]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, [e['id'] for e in entries[640:654]])
        canonical = lambda obj: hashlib.sha256(json.dumps(
            obj, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
        self.assertEqual(canonical(historical_entries(entries[:640])),
                         '276531a9f5db95a2d4a57e02e8f03f6f5f6e56eae41491587971f4d6cbbba3d7')
        all_candidates = self.pre_candidates
        self.assertEqual(len(all_candidates), 942)
        self.assertEqual(len([c for c in all_candidates if c['id'] not in self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | {'page-429-ref-406-01', 'page-674-ref-355-02'}]), 907)
        self.assertEqual(canonical(historical_candidates([c for c in all_candidates if c['id'] not in self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | {'page-429-ref-406-01', 'page-674-ref-355-02'}])),
                         'c6106ee372903e15b1d891bfec9257b49e5fb5b78df207962500e77271e5aaee')
        self.assertEqual(release['original_source_verification'], 'filing_only')
        self.assertNotIn('quote', json.dumps(release).lower())
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            for row in rows:
                c = candidates[row['candidate_id']]
                self.assertEqual((c['status'], c.get('review_note'), c.get('reviewed_on')),
                                 ('image_reviewed', None, None))
                self.assertEqual((row['viewer_page'], row['beleg_number']),
                                 (c['viewer_page'], c['beleg_number']))
                self.assertEqual(db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                                            (row['candidate_id'],)).fetchone(), ('image_reviewed', None, None))
                for eid in row['entry_ids']:
                    e = next(e for e in entries[640:654] if e['id'] == eid)
                    self.assertIn((row['viewer_page'], row['beleg_number']),
                                  {(fc['viewer_page'], fc['beleg_number']) for fc in e['filing_citations']})
                    self.assertTrue(all(source['verification'] == 'filing_only' for source in e['sources']))
                    self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?', (eid,)).fetchone()[0], e['quote'])
        self.assertEqual(len({e['quote'] for e in entries[640:654]}), 14)

    def test_multiquote_wave9_five_anchors_twelve_quotes_and_hold(self):
        release = json.loads((ROOT / 'data/multiquote_wave9_release.json').read_text())
        entries = self.pre_evidence
        candidates = {c['id']: c for c in self.pre_candidates}
        rows = release['entries']
        self.assertEqual([r['candidate_id'] for r in rows],
                         ['page-308-ref-62-02', 'page-330-ref-89-01', 'page-336-ref-209-01',
                          'page-431-ref-229-01', 'page-348-ref-80-01'])
        self.assertEqual([len(r['entry_ids']) for r in rows], [2, 2, 3, 3, 2])
        ids = [eid for r in rows for eid in r['entry_ids']]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, [e['id'] for e in entries[654:666]])
        self.assertEqual(len({e['quote'] for e in entries[654:666]}), 12)
        canonical = lambda obj: hashlib.sha256(json.dumps(
            obj, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
        self.assertEqual(canonical(historical_entries(entries[:654])),
                         'b146eb6c62d5a8ff28e362c6598710122653006fdf083a0cb7d2ebdae3e94edf')
        untouched = [before_wave2(c) for c in candidates.values() if c['id'] not in {r['candidate_id'] for r in rows} | self.wave10_ids() | self.wave11_ids() | {'page-429-ref-406-01', 'page-674-ref-355-02'}]
        self.assertEqual(len(untouched), 913)
        self.assertEqual(canonical(historical_candidates(untouched)),
                         '97e32a0425f4ee7bd570242fba339366a4f904fe8ddceaa16d37d85132dde4f7')
        self.assertEqual(release['original_source_verification'], 'filing_only')
        self.assertNotIn('quote', json.dumps(release).lower())
        self.assertNotIn('local/', json.dumps(release))
        self.assertEqual(release['holds'][0]['candidate_id'], 'page-507-ref-165-01')
        self.assertEqual(candidates['page-507-ref-165-01']['status'], 'needs_adjudication')
        self.assertNotIn('filing-p507-b165-brandner-2025-06-25', {e['id'] for e in entries})
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            for row in rows:
                c = candidates[row['candidate_id']]
                self.assertEqual((c['status'], c.get('review_note'), c.get('reviewed_on')),
                                 ('image_reviewed', None, None))
                self.assertEqual((row['viewer_page'], row['beleg_number']),
                                 (c['viewer_page'], c['beleg_number']))
                self.assertEqual(db.execute('SELECT status FROM ocr_candidates WHERE id=?',
                                            (row['candidate_id'],)).fetchone(), ('image_reviewed',))
                for eid in row['entry_ids']:
                    e = next(e for e in entries[654:666] if e['id'] == eid)
                    self.assertTrue(all(s['verification'] == 'filing_only' for s in e['sources']))
                    self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?', (eid,)).fetchone(),
                                     (e['quote'],))
            for eid in ('filing-p337-b209-klimafluechtlinge', 'filing-p337-b209-fachkraefte'):
                e = next(e for e in entries if e['id'] == eid)
                self.assertEqual(e['page_refs'], [337])
                self.assertEqual(e['filing_citations'][0]['viewer_page'], 337)
                self.assertIn('Belegzeile Nr. 209 steht auf Viewer-Seite 336', e['notes'])

    def test_fast_quote_wave8_exact_delta_and_metadata_correction(self):
        log = json.loads((ROOT / 'data/fast_quote_wave8.json').read_text())
        evidence = self.pre_evidence
        candidates = {c['id']: c for c in self.pre_candidates}
        self.assertEqual((len(log['entries']), len(evidence[625:640])), (17, 15))
        self.assertEqual(len({r['candidate_id'] for r in log['entries']}), 17)
        self.assertEqual({r['entry_id'] for r in log['entries']}, {e['id'] for e in evidence[625:640]})
        self.assertEqual([r['entry_id'] for r in log['entries'] if r['candidate_id'] in
            ('page-395-ref-559-02','page-620-ref-559-02')], ['filing-p395-b559'] * 2)
        self.assertEqual([r['entry_id'] for r in log['entries'] if r['candidate_id'] in
            ('page-401-ref-605-01','page-626-ref-605-02')], ['filing-p400-401-626-b605'] * 2)
        self.assertEqual(log['holds'][0]['candidate_id'], 'page-586-ref-573-01')
        self.assertEqual(candidates['page-586-ref-573-01']['status'], 'image_reviewed')  # wave 11 resolved this hold
        self.assertEqual(log['original_source_verification'], 'filing_only')
        self.assertNotIn('local/', json.dumps(log))
        self.assertNotIn('quote', json.dumps(log).replace('fast_quote', ''))
        self.assertEqual(log['metadata_correction']['entry_id'], 'filing-p399-b255')
        old = next(e for e in evidence if e['id'] == 'filing-p399-b255')
        self.assertEqual(old['actors'][0]['name'], 'Marie-Thérèse Kaiser')
        self.assertEqual(old['sources'][0]['title'], 'Marie-Thérèse Kaiser: Beleg 255 (beschreibender Titel)')
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            for row in log['entries']:
                c, e = candidates[row['candidate_id']], next(e for e in evidence[625:640] if e['id']==row['entry_id'])
                self.assertEqual((c['viewer_page'], c['beleg_number']),
                    next((x['viewer_page'], x['beleg_number']) for x in e['filing_citations']
                         if x['viewer_page']==c['viewer_page']))
                self.assertEqual((c['status'],c.get('review_note'),c.get('reviewed_on')),
                                 ('image_reviewed',None,None))
                self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?', (e['id'],)).fetchone()[0],e['quote'])
                self.assertTrue(all(source['verification']=='filing_only' for source in e['sources']))

    def test_fast_quote_wave7_exact_delta_and_holds(self):
        log = json.loads((ROOT / 'data/fast_quote_wave7.json').read_text())
        evidence = self.pre_evidence
        candidates = {c['id']: c for c in self.pre_candidates}
        self.assertEqual((len(log['entries']), len(log['holds']), len(evidence[604:625])), (21, 9, 21))
        self.assertEqual([r['entry_id'] for r in log['entries']], [e['id'] for e in evidence[604:625]])
        self.assertEqual(len({r['candidate_id'] for r in log['entries'] + log['holds']}), 30)
        self.assertEqual(log['original_source_verification'], 'filing_only')
        self.assertIn('Einmaliger Abgleich', log['method'])
        self.assertEqual({r['candidate_id'] for r in log['holds'] if 'Akteurname' in r['category']},
                         {'page-399-ref-244-01'})
        self.assertNotIn('local/', json.dumps(log))
        self.assertNotIn('quote', json.dumps(log).replace('fast_quote', ''))
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            for row, entry in zip(log['entries'], evidence[604:625]):
                candidate = candidates[row['candidate_id']]
                self.assertEqual((candidate['viewer_page'], candidate['beleg_number']),
                                 (row['viewer_page'], row['beleg_number']))
                self.assertIn((row['viewer_page'], row['beleg_number']),
                              {(c['viewer_page'], c['beleg_number']) for c in entry['filing_citations']})
                self.assertEqual((candidate['status'], candidate.get('review_note'), candidate.get('reviewed_on')),
                                 ('image_reviewed', None, None))
                self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?', (entry['id'],)).fetchone()[0], entry['quote'])
                self.assertTrue(all(source['verification'] == 'filing_only' for source in entry['sources']))
            for row in log['holds']:
                if row['candidate_id'] not in self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS:
                    self.assertNotEqual(candidates[row['candidate_id']]['status'], 'image_reviewed')
        hannover = next(e for e in evidence[604:625] if e['id'] == 'filing-p230-b86')
        self.assertEqual(next(a['name'] for a in hannover['actors'] if a['id'] == 'afd-hannover-stadt'),
                         'AfD Hannover-Stadt')
        self.assertNotIn('filing-p399-b244', {e['id'] for e in evidence[:625]})

    def test_fast_quote_wave6_exact_delta_and_holds(self):
        log = json.loads((ROOT / 'data/fast_quote_wave6.json').read_text())
        evidence = self.pre_evidence
        candidates = {c['id']: c for c in self.pre_candidates}
        self.assertEqual((len(log['entries']), len(log['holds']), len(log['already_covered']), len(evidence[585:604])), (19, 20, 2, 19))
        self.assertEqual([r['entry_id'] for r in log['entries']], [e['id'] for e in evidence[585:604]])
        self.assertEqual(len({r['candidate_id'] for r in log['entries'] + log['holds'] + log['already_covered']}), 41)
        self.assertEqual(log['original_source_verification'], 'filing_only')
        self.assertEqual({r['candidate_id'] for r in log['holds'] if 'Akteur-ID' in r['category']}, {'page-463-ref-270-02'})
        self.assertEqual({r['candidate_id'] for r in log['already_covered']}, {'page-620-ref-559-02', 'page-626-ref-605-02'})
        self.assertIn('page-495-ref-237-03', self.wave6_ids())
        self.assertEqual(evidence[585:604][1]['topics'], [{'id': 'citizenship', 'label': 'Einbürgerung'}])
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            for row, entry in zip(log['entries'], evidence[585:604]):
                candidate = candidates[row['candidate_id']]
                self.assertEqual((candidate['viewer_page'], candidate['beleg_number']), (row['viewer_page'], row['beleg_number']))
                self.assertIn((row['viewer_page'], row['beleg_number']), {(c['viewer_page'], c['beleg_number']) for c in entry['filing_citations']})
                self.assertEqual((candidate['status'], candidate.get('review_note'), candidate.get('reviewed_on')), ('image_reviewed', None, None))
                self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?', (entry['id'],)).fetchone()[0], entry['quote'])
                self.assertTrue(all(source['verification'] == 'filing_only' for source in entry['sources']))
            for row in log['holds'] + log['already_covered']:
                if row['candidate_id'] not in self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS:
                    self.assertNotEqual(candidates[row['candidate_id']]['status'], 'image_reviewed')

    def test_fast_quote_wave5_exact_delta_and_holds(self):
        log = json.loads((ROOT / 'data/fast_quote_wave5.json').read_text())
        evidence = self.pre_evidence
        candidates = {c['id']: c for c in self.pre_candidates}
        self.assertEqual((len(log['entries']), len(log['holds']), len(evidence[573:585])), (12, 8, 12))
        self.assertEqual([r['entry_id'] for r in log['entries']], [e['id'] for e in evidence[573:585]])
        self.assertEqual(len({r['candidate_id'] for r in log['entries'] + log['holds']}), 20)
        self.assertEqual(log['original_source_verification'], 'filing_only')
        self.assertEqual({r['candidate_id'] for r in log['holds'] if r['category'] ==
                          'offener Geschwisteranker derselben Seite/Belegnummer'},
                         {'page-395-ref-559-02', 'page-401-ref-605-01', 'page-495-ref-237-03'})
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            for row, entry in zip(log['entries'], evidence[573:585]):
                candidate = candidates[row['candidate_id']]
                self.assertEqual((candidate['viewer_page'], candidate['beleg_number']),
                                 (row['viewer_page'], row['beleg_number']))
                self.assertEqual((entry['filing_citations'][0]['viewer_page'],
                                  entry['filing_citations'][0]['beleg_number']),
                                 (row['viewer_page'], row['beleg_number']))
                self.assertEqual((candidate['status'], candidate.get('review_note'), candidate.get('reviewed_on')),
                                 ('image_reviewed', None, None))
                self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?', (entry['id'],)).fetchone()[0], entry['quote'])
                self.assertTrue(all(source['verification'] == 'filing_only' for source in entry['sources']))
            for row in log['holds']:
                if row['candidate_id'] in self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS | {'page-495-ref-237-03'}:
                    self.assertEqual(candidates[row['candidate_id']]['status'], 'image_reviewed')  # resolved in wave 6
                else:
                    self.assertNotEqual(candidates[row['candidate_id']]['status'], 'image_reviewed')

    def test_fast_quote_wave4_exact_delta_and_holds(self):
        log = json.loads((ROOT / 'data/fast_quote_wave4.json').read_text())
        evidence = self.pre_evidence
        candidates = {c['id']: c for c in self.pre_candidates}
        self.assertEqual((len(log['entries']), len(log['holds']), len(evidence[562:573])), (11, 9, 11))
        self.assertEqual([r['entry_id'] for r in log['entries']], [e['id'] for e in evidence[562:573]])
        self.assertEqual(len({r['candidate_id'] for r in log['entries'] + log['holds']}), 20)
        self.assertEqual(log['original_source_verification'], 'filing_only')
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            for row, entry in zip(log['entries'], evidence[562:573]):
                candidate = candidates[row['candidate_id']]
                self.assertEqual((candidate['viewer_page'], candidate['beleg_number']),
                                 (row['viewer_page'], row['beleg_number']))
                self.assertEqual(entry['filing_citations'][0]['viewer_page'], row['viewer_page'])
                self.assertEqual(entry['filing_citations'][0]['beleg_number'], row['beleg_number'])
                self.assertEqual((candidate['status'], candidate.get('review_note'), candidate.get('reviewed_on')),
                                 ('image_reviewed', None, None))
                self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?', (entry['id'],)).fetchone()[0], entry['quote'])
                self.assertTrue(all(source['verification'] == 'filing_only' for source in entry['sources']))
            for row in log['holds']:
                if row['candidate_id'] not in self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS:
                    self.assertNotEqual(candidates[row['candidate_id']]['status'], 'image_reviewed')

    def test_fast_quote_wave3_exact_delta_and_holds(self):
        log = json.loads((ROOT / 'data/fast_quote_wave3.json').read_text())
        evidence = self.pre_evidence
        candidates = {c['id']: c for c in self.pre_candidates}
        self.assertEqual((len(log['entries']), len(log['holds']), len(evidence[545:562])), (17, 3, 17))
        self.assertEqual([r['entry_id'] for r in log['entries']], [e['id'] for e in evidence[545:562]])
        self.assertEqual(len({r['candidate_id'] for r in log['entries']}), 17)
        self.assertEqual({r['candidate_id'] for r in log['holds']},
                         {'page-074-ref-15-02', 'page-077-ref-21-03', 'page-161-ref-29-03'})
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            for row, entry in zip(log['entries'], evidence[545:562]):
                candidate = candidates[row['candidate_id']]
                self.assertEqual((candidate['viewer_page'], candidate['beleg_number']),
                                 (row['viewer_page'], row['beleg_number']))
                self.assertEqual((candidate['status'], candidate.get('review_note'), candidate.get('reviewed_on')),
                                 ('image_reviewed', None, None))
                self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?', (entry['id'],)).fetchone()[0], entry['quote'])
                self.assertTrue(all(source['verification'] == 'filing_only' for source in entry['sources']))
            for row in log['holds']:
                if row['candidate_id'] not in self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS:
                    self.assertNotEqual(candidates[row['candidate_id']]['status'], 'image_reviewed')

    def test_fast_quote_wave2_exact_delta_and_holds(self):
        log = json.loads((ROOT/'data/fast_quote_wave2.json').read_text())
        evidence = self.pre_evidence
        candidates = self.pre_candidates
        rows = log['entries']
        self.assertEqual((len(rows), len(log['holds']), len(evidence[528:545])), (17, 3, 17))
        self.assertEqual(len({r['candidate_id'] for r in rows}), 17)
        self.assertEqual([r['entry_id'] for r in rows], [r['id'] for r in evidence[528:545]])
        self.assertEqual({r['candidate_id'] for r in log['holds']},
                         {'page-162-ref-41-01', 'page-280-ref-200-02', 'page-213-ref-40-03'})
        by_id = {r['id']: r for r in candidates}
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            for row, entry in zip(rows, evidence[528:545]):
                candidate = by_id[row['candidate_id']]
                self.assertEqual((candidate['viewer_page'], candidate['beleg_number']),
                                 (row['viewer_page'], row['beleg_number']))
                self.assertEqual((candidate['status'], candidate.get('review_note'), candidate.get('reviewed_on')),
                                 ('image_reviewed', None, None))
                self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?', (entry['id'],)).fetchone()[0], entry['quote'])
                self.assertTrue(all(source['verification'] == 'filing_only' for source in entry['sources']))
            for row in log['holds']:
                if row['candidate_id'] not in self.multiquote_ids():
                    self.assertNotEqual(by_id[row['candidate_id']]['status'], 'image_reviewed')

    def test_image_discovery_public_audit_is_a_checked_subset(self):
        audit = json.loads((ROOT / 'data/page_discovery_242a_quote_audit.json').read_text())
        evidence = json.loads((ROOT / 'data/evidence.json').read_text())
        candidates = json.loads((ROOT / 'data/ocr_candidates.json').read_text())
        with sqlite3.connect(':memory:') as db:
            populate(db, MANIFEST, evidence, candidates,
                     json.loads((ROOT / 'data/ocr_inventory.json').read_text()),
                     json.loads((ROOT / 'data/page_reviews.json').read_text()),
                     json.loads((ROOT / 'data/page_scans.json').read_text()),
                     json.loads((ROOT / 'data/page_scan_pilot_20261217_audit.json').read_text()), audit)
            self.assertEqual(db.execute('SELECT evidence_id,citation_page FROM page_discovery_evidence').fetchall(),
                             [('filing-p505-b242a-brandner-video', 505)])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 1039)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM ocr_candidates').fetchone()[0], 1043)

    def test_image_discovery_rejects_tampering_and_collision(self):
        audit = json.loads((ROOT / 'data/page_discovery_242a_quote_audit.json').read_text())
        evidence = json.loads((ROOT / 'data/evidence.json').read_text())
        candidates = json.loads((ROOT / 'data/ocr_candidates.json').read_text())
        scans = json.loads((ROOT / 'data/page_scans.json').read_text())
        scan_audit = json.loads((ROOT / 'data/page_scan_pilot_20261217_audit.json').read_text())
        inventory = json.loads((ROOT / 'data/ocr_inventory.json').read_text())
        reviews = json.loads((ROOT / 'data/page_reviews.json').read_text())
        with closing(sqlite3.connect(':memory:')) as db, self.assertRaisesRegex(ValueError, 'requires its public provenance audit'):
            populate(db, MANIFEST, evidence, candidates, inventory, reviews, page_discovery_audit=None)
        for variant in ('wrong_beleg', 'wrong_hash', 'wrong_qc', 'missing_scan', 'duplicate', 'ocr_collision'):
            a, e, c, s, sa = map(copy.deepcopy, (audit, evidence, candidates, scans, scan_audit))
            if variant == 'wrong_beleg':
                a['entries'][0]['beleg_number_exact'] = '242'
            elif variant == 'wrong_hash':
                a['entries'][0]['entry_canonical_sha256'] = '0' * 64
            elif variant == 'wrong_qc':
                a['entries'][0]['qc_file_sha256'] = '0' * 64
            elif variant == 'missing_scan':
                s['scans'] = [r for r in s['scans'] if r['page'] != 505]
                sa['entries'] = [r for r in sa['entries'] if r['page'] != 505]
            elif variant == 'duplicate':
                a['entries'].append(copy.deepcopy(a['entries'][0]))
            else:
                c['entries'].append({**c['entries'][0], 'id': 'page-505-ref-242a-01',
                                     'viewer_page': 505, 'beleg_number': '242a',
                                     'image_sha256': MANIFEST['pages'][504]['sha256']})
            with self.subTest(variant=variant), closing(sqlite3.connect(':memory:')) as db, self.assertRaises(ValueError):
                populate(db, MANIFEST, e, c, inventory, reviews, s, sa, a)

    def test_committed_database_separates_unverified_ocr_from_reviewed_evidence(self):
        uri = f'file:{ROOT / "data/afd.sqlite"}?mode=ro'
        with sqlite3.connect(uri, uri=True) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM pages').fetchone()[0], 682)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 1039)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM page_discovery_evidence').fetchone()[0], 1)
            self.assertEqual(dict(db.execute('SELECT status,COUNT(*) FROM ocr_candidates GROUP BY status')),
                             {'citation_checked': 198, 'needs_adjudication': 17,
                              'image_reviewed': 826, 'rejected': 2})
            self.assertEqual(db.execute('SELECT COUNT(*) FROM page_progress').fetchone()[0], 682)
            self.assertEqual(db.execute('SELECT SUM(ocr_anchor_count) FROM page_progress').fetchone()[0], 1117)
            self.assertEqual(db.execute('SELECT SUM(indexed_ocr_count) FROM page_progress').fetchone()[0], 215)
            self.assertEqual(db.execute('SELECT SUM(image_checked_count) FROM page_progress').fetchone()[0], 1244)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM page_progress WHERE full_review_status='complete'").fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM sources').fetchone()[0], 969)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM filing_citations').fetchone()[0], 933)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM unnumbered_citations').fetchone()[0], 131)
            self.assertEqual(db.execute('SELECT COUNT(DISTINCT page) FROM evidence_pages').fetchone()[0], 479)
            self.assertEqual(db.execute("SELECT id FROM evidence WHERE id='stendal-facebook-2025-06-04'").fetchone()[0], 'stendal-facebook-2025-06-04')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual([x[0] for x in db.execute('SELECT page FROM pages ORDER BY page')], list(range(1, 683)))
            self.assertEqual(db.execute('SELECT source_url, sha256 FROM pages WHERE page=261').fetchone(),
                             (MANIFEST['pages'][260]['url'], MANIFEST['pages'][260]['sha256']))
            self.assertEqual(db.execute("SELECT value FROM metadata WHERE key='publication_policy'").fetchone()[0],
                             'reviewed_evidence_and_labeled_ocr_anchors')

    def test_individual_review_measurement_matches_published_statuses(self):
        data = json.loads((ROOT / 'data/process_runs.json').read_text(encoding='utf-8'))
        run = next(x for x in data['runs'] if x['batch_id'] == 'ocr-individual-10')
        decisions = run['decisions']
        self.assertEqual(len(decisions), 10)
        self.assertEqual(len({x['candidate_id'] for x in decisions}), 10)
        self.assertEqual(sum(x['decision'] == 'evidence_ready' for x in decisions), 7)
        self.assertEqual(sum(x['decision'] == 'citation_only' for x in decisions), 2)
        self.assertEqual(sum(x['decision'] == 'needs_adjudication' for x in decisions), 1)
        self.assertAlmostEqual(sum(x['elapsed_seconds'] for x in decisions), run['review_seconds_reported'], places=2)
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            for row in decisions:
                status = db.execute('SELECT status FROM ocr_candidates WHERE id=?', (row['candidate_id'],)).fetchone()
                self.assertIsNotNone(status, row['candidate_id'])
                expected = {'evidence_ready': 'image_reviewed', 'citation_only': 'citation_checked',
                            'needs_adjudication': 'needs_adjudication'}[row['decision']]
                self.assertEqual(status[0], ('image_reviewed' if row['candidate_id'] in self.wave3_ids() | self.wave4_ids() | self.wave5_ids() | self.wave6_ids() | self.wave7_ids() | self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS else expected), row['candidate_id'])

    def test_statistics_partition_pages_and_anchors_without_claiming_full_review(self):
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            total = db.execute('SELECT COUNT(*) FROM pages').fetchone()[0]
            with_anchors = db.execute('SELECT COUNT(*) FROM page_progress WHERE ocr_anchor_count > 0').fetchone()[0]
            without_anchors = db.execute('SELECT COUNT(*) FROM page_progress WHERE ocr_anchor_count = 0').fetchone()[0]
            self.assertEqual((total, with_anchors, without_anchors), (682, 469, 213))
            self.assertEqual(with_anchors + without_anchors, total)
            discovered = db.execute('SELECT SUM(ocr_anchor_count) FROM page_progress').fetchone()[0]
            indexed = db.execute('SELECT COUNT(*) FROM ocr_candidates').fetchone()[0]
            statuses = dict(db.execute('SELECT status, COUNT(*) FROM ocr_candidates GROUP BY status'))
            self.assertEqual((discovered, indexed, discovered - indexed), (1117, 1043, 74))
            self.assertEqual(sum(statuses.values()), indexed)
            self.assertEqual(sum(statuses.get(s, 0) for s in
                                 ('image_reviewed', 'citation_checked', 'needs_adjudication', 'rejected')), 1043)
            self.assertEqual(db.execute("""SELECT COUNT(DISTINCT viewer_page) FROM ocr_candidates
                WHERE status IN ('image_reviewed','citation_checked','needs_adjudication','rejected')""").fetchone()[0], 453)
            self.assertEqual(db.execute('SELECT COUNT(DISTINCT page) FROM evidence_pages').fetchone()[0], 479)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM page_progress WHERE full_review_status='complete'").fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0] - statuses['image_reviewed'], 213)

    def test_public_page_sightings_are_exact_frozen_pilot_partition(self):
        expected = [7, 12, 19, 21, 41, 43, 46, 48, 50, 51,
                    103, 108, 109, 110, 111, 112, 113, 114, 126, 127,
                    154, 155, 166, 275, 276, 277, 302, 305, 322, 325,
                    326, 407, 467, 470, 482, 486, 489, 491, 505, 506,
                    515, 520, 536, 537, 551, 556, 630, 654, 655, 676]
        scans = json.loads((ROOT / 'data/page_scans.json').read_text(encoding='utf-8'))['scans']
        audit = json.loads((ROOT / 'data/page_scan_pilot_20261217_audit.json').read_text(encoding='utf-8'))['entries']
        self.assertEqual([r['page'] for r in scans], expected)
        self.assertEqual([r['page'] for r in audit], expected)
        self.assertEqual([r['page'] for r in audit if 'corrected_record_sha256' in r], [114, 520])
        self.assertTrue(all(r['qc'] == 'pass' for r in audit))
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            self.assertEqual([r[0] for r in db.execute('SELECT page FROM page_discovery_scans ORDER BY page')], expected)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM page_progress WHERE full_review_status='complete'").fetchone()[0], 0)

    def test_public_page_sightings_match_exact_qc_audit_without_pinning_zero(self):
        scans = json.loads((ROOT / 'data/page_scans.json').read_text(encoding='utf-8'))
        audit = json.loads((ROOT / 'data/page_scan_pilot_20261217_audit.json').read_text(encoding='utf-8'))
        self.assertEqual({(r['page'], r['image_sha256']) for r in scans['scans']},
                         {(r['page'], r['image_sha256']) for r in audit['entries']})
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            self.assertEqual(set(db.execute('SELECT page,image_sha256 FROM page_discovery_scans')),
                             {(r['page'], r['image_sha256']) for r in audit['entries']})
            self.assertEqual(db.execute("SELECT COUNT(*) FROM page_progress WHERE full_review_status='complete'").fetchone()[0], 0)

    def test_sighted_page_is_separate_from_ocr_inventory_and_full_completion(self):
        scans = {'schema_version': 1, 'scans': [self.scan_row()]}
        audit = {'schema_version': 1, 'entries': [self.audit_row()]}
        with sqlite3.connect(':memory:') as db:
            populate(db, MANIFEST, {'schema_version': 2, 'entries': []},
                     page_scans=scans, page_scan_audit=audit)
            self.assertEqual(db.execute('SELECT page,status,reviewer,reviewed_on FROM page_discovery_scans').fetchone(),
                             (1, 'image_sighted_for_anchor_discovery', 'qc-reviewer-2', '2026-12-17'))
            self.assertEqual(db.execute('SELECT SUM(ocr_anchor_count),SUM(indexed_ocr_count) FROM page_progress').fetchone(), (0, 0))
            self.assertEqual(db.execute("SELECT full_review_status FROM page_progress WHERE page=1").fetchone()[0], 'not_reviewed')

    def test_single_read_sightings_exact_public_partition(self):
        rows = json.loads((ROOT / 'data/page_single_read_sightings.json').read_text())['sightings']
        qc = {r['page'] for r in json.loads((ROOT / 'data/page_scans.json').read_text())['scans']}
        inventory = {r['page']: r for r in json.loads((ROOT / 'data/ocr_inventory.json').read_text())['pages']}
        self.assertEqual(len(rows), len({r['page'] for r in rows}))
        self.assertEqual(len(rows), 40)
        self.assertFalse({r['page'] for r in rows} & qc)
        new_zero = {70, 189, 283, 306, 334, 366, 446, 587}
        new_ocr = {96, 173, 205, 351, 545, 637, 659, 674}
        new = [r for r in rows if r['reviewed_on'] == '2026-12-18']
        self.assertEqual({r['page'] for r in new}, new_zero | new_ocr)
        self.assertEqual({r['page'] for r in new if inventory[r['page']]['ocr_anchor_count'] == 0}, new_zero)
        self.assertEqual({r['page'] for r in new if inventory[r['page']]['ocr_anchor_count'] > 0}, new_ocr)
        manifest = {r['page']: r['sha256'] for r in json.loads((ROOT / 'data/pages.json').read_text())['pages']}
        self.assertTrue(all(r['image_sha256'] == manifest[r['page']] for r in new))
        self.assertEqual({r['reviewer'] for r in new if r['page'] in new_zero}, {'sa-4-6050ba7a'})
        self.assertEqual({r['reviewer'] for r in new if r['page'] in new_ocr}, {'sa-5-2e5acb15'})
        self.assertTrue(all(r['status'] == 'image_sighted_single_read' and
                            r['note'] == 'Seite einmalig zur Ankersuche am Bild gesichtet; keine Vollseitenprüfung.'
                            for r in new))
        self.assertTrue(all(inventory[r['page']]['ocr_anchor_count'] == 0 for r in rows if r not in new))
        self.assertEqual(len(qc | {r['page'] for r in rows}), 90)
        self.assertEqual(len([r for r in new if inventory[r['page']]['ocr_anchor_count'] > 0]), 8)
        self.assertEqual(len(json.loads((ROOT / 'data/page_reviews.json').read_text())['completed_pages']), 0)
        self.assertEqual(len(json.loads((ROOT / 'data/evidence.json').read_text())['entries']), 1039)
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            self.assertEqual(set(db.execute('SELECT page,image_sha256 FROM page_single_read_sightings')),
                             {(r['page'], r['image_sha256']) for r in rows})
            self.assertEqual(db.execute('SELECT COUNT(*) FROM page_discovery_scans').fetchone()[0], 50)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM page_single_read_sightings').fetchone()[0], 40)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM page_progress WHERE full_review_status='complete'").fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 1039)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM ocr_candidates').fetchone()[0], 1043)

    def test_single_read_validation_and_empty_lane(self):
        good = {'page': 2, 'image_sha256': MANIFEST['pages'][1]['sha256'],
                'status': 'image_sighted_single_read', 'reviewer': 'sa-0-71d6db68',
                'reviewed_on': '2026-12-17',
                'note': 'Seite einmalig zur Ankersuche am Bild gesichtet; keine Vollseitenprüfung.'}
        def build(doc, **kwargs):
            with sqlite3.connect(':memory:') as db:
                populate(db, MANIFEST, {'schema_version': 2, 'entries': []},
                         page_single_reads=doc, **kwargs)
                return db.execute('SELECT COUNT(*) FROM page_single_read_sightings').fetchone()[0]
        self.assertEqual(build({'schema_version': 1, 'sightings': []}), 0)
        self.assertEqual(build({'schema_version': 1, 'sightings': [good]}), 1)
        variants = [
            {'schema_version': 1, 'sightings': [good, good]},
            {'schema_version': 1, 'sightings': [{k: v for k, v in good.items() if k != 'note'}]},
            {'schema_version': 1, 'sightings': [{**good, 'image_sha256': '0' * 64}]},
            {'schema_version': 1, 'sightings': [{**good, 'reviewed_on': '2026-02-30'}]},
            {'schema_version': 1, 'sightings': [{**good, 'reviewer': 'QC'}]},
            {'schema_version': 1, 'sightings': [{**good, 'status': 'complete'}]},
            {'schema_version': 1, 'sightings': [{**good, 'note': 'private quotation'}]},
            {'schema_version': 1, 'sightings': [{**good, 'page': True}]},
            {'schema_version': 1, 'sightings': [good], 'extra': []},
        ]
        for doc in variants:
            with self.subTest(doc=doc), self.assertRaises((ValueError, KeyError)):
                build(doc)
        with self.assertRaisesRegex(ValueError, 'overlapping'):
            build({'schema_version': 1, 'sightings': [{**good, 'page': 1,
                   'image_sha256': MANIFEST['pages'][0]['sha256']}]},
                  page_scans={'schema_version': 1, 'scans': [self.scan_row()]},
                  page_scan_audit={'schema_version': 1, 'entries': [self.audit_row()]})

    @staticmethod
    def scan_row():
        return {'page': 1, 'image_sha256': MANIFEST['pages'][0]['sha256'],
                'status': 'image_sighted_for_anchor_discovery', 'reviewer': 'qc-reviewer-2',
                'reviewed_on': '2026-12-17', 'note': 'Seite zur Ankersuche am Bild gesichtet.'}

    @staticmethod
    def audit_row():
        return {'page': 1, 'image_sha256': MANIFEST['pages'][0]['sha256'],
                'first_pass_record_sha256': 'a' * 64, 'first_reviewer_handle': 'first-reviewer-1',
                'qc_record_sha256': 'b' * 64, 'qc_reviewer_handle': 'qc-reviewer-2', 'qc': 'pass'}

    def test_page_scan_requires_independent_audit_not_bare_reviewer(self):
        with sqlite3.connect(':memory:') as db, self.assertRaisesRegex(ValueError, 'audit'):
            populate(db, MANIFEST, {'schema_version': 2, 'entries': []},
                     page_scans={'schema_version': 1, 'scans': [{**self.scan_row(), 'reviewer': 'QC'}]}
                     )

    def test_page_scan_audit_rejects_mismatches_and_fabricated_qc(self):
        scan, audit = self.scan_row(), self.audit_row()
        cases = [([scan], [], 'missing audit'), ([], [audit], 'orphan audit'),
                 ([scan], [{**audit, 'image_sha256': '0'*64}], 'image mismatch'),
                 ([scan], [audit, audit], 'duplicate audit'),
                 ([scan], [{**audit, 'qc': 'hold'}], 'non-pass QC'),
                 ([scan], [{**audit, 'qc_reviewer_handle': 'QC'}], 'generic QC'),
                 ([scan], [{**audit, 'first_reviewer_handle': audit['qc_reviewer_handle']}], 'same reviewer'),
                 ([scan], [{**audit, 'qc_record_sha256': 'x'*64}], 'invalid hash'),
                 ([{**scan, 'reviewer': 'QC'}], [audit], 'reviewer mismatch'),
                 ([scan], [{**audit, 'private_lead': 'not public'}], 'unexpected field')]
        for rows, entries, reason in cases:
            with self.subTest(reason=reason), sqlite3.connect(':memory:') as db:
                with self.assertRaises((ValueError, KeyError, TypeError)):
                    populate(db, MANIFEST, {'schema_version': 2, 'entries': []},
                             page_scans={'schema_version': 1, 'scans': rows},
                             page_scan_audit={'schema_version': 1, 'entries': entries})

    def test_page_scan_corrected_record_hash_is_optional_but_validated(self):
        audit = self.audit_row()
        for correction in ('c'*64, None):
            with sqlite3.connect(':memory:') as db:
                entry = {**audit, 'corrected_record_sha256': correction} if correction else audit
                populate(db, MANIFEST, {'schema_version': 2, 'entries': []},
                         page_scans={'schema_version': 1, 'scans': [self.scan_row()]},
                         page_scan_audit={'schema_version': 1, 'entries': [entry]})
        with sqlite3.connect(':memory:') as db, self.assertRaises(ValueError):
            populate(db, MANIFEST, {'schema_version': 2, 'entries': []},
                     page_scans={'schema_version': 1, 'scans': [self.scan_row()]},
                     page_scan_audit={'schema_version': 1, 'entries': [{**audit, 'corrected_record_sha256': 'bad'}]}
                     )

    def test_page_sighting_rejects_unverified_or_sensitive_public_records(self):
        valid = self.scan_row()
        variants = [([valid, valid], 'duplicate'),
                    ([{**valid, 'page': 683}], 'page'),
                    ([{**valid, 'image_sha256': '0'*64}], 'hash'),
                    ([{**valid, 'reviewer': '  '}], 'reviewer'),
                    ([{**valid, 'reviewed_on': '2026-02-30'}], 'date'),
                    ([{**valid, 'status': 'complete'}], 'status'),
                    ([{**valid, 'note': 'Seite gesichtet; private Passage ohne Anführungszeichen'}], 'note_without_quotes'),
                    ([{**valid, 'note': 'Zitat: „nicht freigegebener Wortlaut“'}], 'note'),
                    ([{**valid, 'note': 'Beleg Nr. 74: private Textpassage'}], 'note')]
        for rows, reason in variants:
            with self.subTest(reason=reason), sqlite3.connect(':memory:') as db:
                with self.assertRaises((ValueError, KeyError, TypeError)):
                    populate(db, MANIFEST, {'schema_version': 2, 'entries': []},
                             page_scans={'schema_version': 1, 'scans': rows},
                             page_scan_audit={'schema_version': 1, 'entries': [self.audit_row()]},
                             )

    def test_second_review_batch_has_30_durable_nonduplicated_decisions(self):
        runs = json.loads((ROOT / 'data/process_runs.json').read_text(encoding='utf-8'))['runs']
        run = next(x for x in runs if x['batch_id'] == 'ocr-batch-002')
        decisions = run['decisions']
        self.assertEqual(len(decisions), 30)
        self.assertEqual(len({x['candidate_id'] for x in decisions}), 30)
        self.assertEqual({x['candidate_id'] for x in decisions}.intersection(
            {x['candidate_id'] for x in next(r for r in runs if r['batch_id'] == 'ocr-individual-10')['decisions']}), set())
        self.assertEqual(sum(x['decision'] == 'evidence_ready' for x in decisions), 8)
        self.assertEqual(sum(x['decision'] == 'citation_only' for x in decisions), 20)
        self.assertEqual(sum(x['decision'] == 'needs_adjudication' for x in decisions), 2)
        self.assertAlmostEqual(sum(x['elapsed_seconds'] for x in decisions), run['review_seconds_sum_across_parts'], places=2)
        self.assertLess(run['parallel_review_wall_interval_seconds'], run['review_seconds_sum_across_parts'])
        with self.pre_db as db:
            for row in decisions:
                candidate = db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                                       (row['candidate_id'],)).fetchone()
                expected = {'evidence_ready': 'image_reviewed', 'citation_only': 'citation_checked',
                            'needs_adjudication': 'needs_adjudication'}[row['decision']]
                self.assertEqual(historical_status(row['candidate_id'], candidate[0]), ('image_reviewed' if row['candidate_id'] in self.wave3_ids() | self.wave4_ids() | self.wave5_ids() | self.wave6_ids() | self.wave7_ids() | self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS else expected), row['candidate_id'])
                if expected != 'image_reviewed' and row['candidate_id'] not in SHORT_RELEASE_BASELINE and row['candidate_id'] not in WAVE2_BASELINE and row['candidate_id'] not in self.wave3_ids() | self.wave4_ids() | self.wave5_ids() | self.wave6_ids() | self.wave7_ids() | self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS:
                    self.assertTrue(candidate[1])
                    self.assertEqual(candidate[2], '2026-12-15')

    def test_third_review_batch_has_30_durable_nonduplicated_decisions(self):
        runs = json.loads((ROOT / 'data/process_runs.json').read_text(encoding='utf-8'))['runs']
        run = next(x for x in runs if x['batch_id'] == 'ocr-batch-003')
        decisions = run['decisions']
        self.assertEqual(len(decisions), 30)
        ids = {x['candidate_id'] for x in decisions}
        self.assertEqual(len(ids), 30)
        for earlier in ('ocr-individual-10', 'ocr-batch-002'):
            self.assertFalse(ids.intersection({x['candidate_id'] for x in
                                               next(r for r in runs if r['batch_id'] == earlier)['decisions']}))
        self.assertEqual(sum(x['decision'] == 'evidence_ready' for x in decisions), 23)
        self.assertEqual(sum(x['decision'] == 'citation_only' for x in decisions), 2)
        self.assertEqual(sum(x['decision'] == 'needs_adjudication' for x in decisions), 5)
        self.assertAlmostEqual(sum(x['elapsed_seconds'] for x in decisions),
                               run['review_seconds_sum_across_parts'], places=2)
        self.assertLess(run['parallel_review_wall_interval_seconds'], run['review_seconds_sum_across_parts'])
        with self.pre_db as db:
            for row in decisions:
                candidate = db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                                       (row['candidate_id'],)).fetchone()
                expected = {'evidence_ready': 'image_reviewed', 'citation_only': 'citation_checked',
                            'needs_adjudication': 'needs_adjudication'}[row['decision']]
                self.assertEqual(historical_status(row['candidate_id'], candidate[0]), ('image_reviewed' if row['candidate_id'] in self.wave3_ids() | self.wave4_ids() | self.wave5_ids() | self.wave6_ids() | self.wave7_ids() | self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS else expected), row['candidate_id'])
                if expected != 'image_reviewed' and row['candidate_id'] not in SHORT_RELEASE_BASELINE and row['candidate_id'] not in WAVE2_BASELINE and row['candidate_id'] not in self.wave3_ids() | self.wave4_ids() | self.wave5_ids() | self.wave6_ids() | self.wave7_ids() | self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS:
                    self.assertTrue(candidate[1])
                    self.assertEqual(candidate[2], '2026-12-15')

    def test_fourth_review_batch_has_100_distinct_decisions_and_explicit_rejection(self):
        runs = json.loads((ROOT / 'data/process_runs.json').read_text(encoding='utf-8'))['runs']
        run = next(x for x in runs if x['batch_id'] == 'ocr-batch-004')
        decisions = run['decisions']
        ids = {x['candidate_id'] for x in decisions}
        self.assertEqual(len(decisions), len(ids))
        self.assertEqual(len(ids), 100)
        for earlier in ('ocr-individual-10', 'ocr-batch-002', 'ocr-batch-003'):
            self.assertFalse(ids.intersection({x['candidate_id'] for x in
                                               next(r for r in runs if r['batch_id'] == earlier)['decisions']}))
        self.assertEqual({name: sum(x['decision'] == name for x in decisions)
                          for name in ('evidence_ready', 'citation_only', 'needs_adjudication', 'reject')},
                         {'evidence_ready': 73, 'citation_only': 14, 'needs_adjudication': 12, 'reject': 1})
        self.assertAlmostEqual(sum(x['elapsed_seconds'] for x in decisions),
                               run['review_seconds_sum_across_parts'], places=5)
        self.assertAlmostEqual(sum(run['part_seconds']), run['review_seconds_sum_across_parts'], places=5)
        self.assertLess(run['parallel_review_wall_interval_seconds'], run['review_seconds_sum_across_parts'])
        self.assertEqual(run['independent_qc_items'], 100)
        with self.pre_db as db:
            for row in decisions:
                candidate = db.execute('SELECT status,review_note,reviewed_on,rejection_reason FROM ocr_candidates WHERE id=?',
                                       (row['candidate_id'],)).fetchone()
                self.assertIsNotNone(candidate, row['candidate_id'])
                expected = {'evidence_ready': 'image_reviewed', 'citation_only': 'citation_checked',
                            'needs_adjudication': 'needs_adjudication', 'reject': 'rejected'}[row['decision']]
                self.assertEqual(historical_status(row['candidate_id'], candidate[0]), ('image_reviewed' if row['candidate_id'] in self.wave3_ids() | self.wave4_ids() | self.wave5_ids() | self.wave6_ids() | self.wave7_ids() | self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS else expected), row['candidate_id'])
                if expected in ('citation_checked', 'needs_adjudication') and row['candidate_id'] not in SHORT_RELEASE_BASELINE and row['candidate_id'] not in SHORT_RELEASE_BASELINE and row['candidate_id'] not in WAVE2_BASELINE and row['candidate_id'] not in self.wave3_ids() | self.wave4_ids() | self.wave5_ids() | self.wave6_ids() | self.wave7_ids() | self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS:
                    self.assertTrue(candidate[1])
                    self.assertEqual(candidate[2], '2026-12-15')
                if expected == 'rejected':
                    self.assertIn('33', candidate[3])
                    self.assertIn('2', candidate[3])

    def test_v2_ten_anchor_pilot_has_independent_qc_and_four_explicit_holds(self):
        runs = json.loads((ROOT/'data/process_runs.json').read_text())['runs']
        run = next(x for x in runs if x['batch_id'] == 'ocr-batch-005-pilot10')
        self.assertEqual(len(run['decisions']), 10)
        self.assertEqual(len({x['candidate_id'] for x in run['decisions']}), 10)
        self.assertEqual((run['evidence_promoted'], run['needs_adjudication'],run['independent_qc_items']), (6,4,10))
        self.assertEqual(run['coordinator_corrections'], 1)
        self.assertEqual(run['ocr_only_warnings_acknowledged'], 5)
        self.assertAlmostEqual(sum(x['elapsed_seconds'] for x in run['decisions']),
                               run['review_seconds_sum_across_parts'], places=5)
        audit = json.loads((ROOT/'data/ocr_batch_005_pilot10_quote_audit.json').read_text())
        self.assertEqual([x['candidate_id'] for x in audit['entries']],
                         [x['candidate_id'] for x in run['decisions']])
        public_open = {x['candidate_id']: x['reason'] for x in audit['entries']
                       if x['decision'] == 'needs_adjudication'}
        self.assertEqual(len(public_open), 4)
        for reason in public_open.values():
            self.assertNotIn('„', reason, 'Open decisions must not publish deferred quote text')
        with self.pre_db as db:
            for row in audit['entries']:
                candidate = db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                                       (row['candidate_id'],)).fetchone()
                self.assertIsNotNone(candidate)
                if row['decision'] == 'evidence_ready':
                    self.assertEqual(candidate, ('image_reviewed', None, None))
                else:
                    self.assertEqual(historical_status(row['candidate_id'], candidate[0]), 'image_reviewed' if row['candidate_id'] in self.wave4_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS else 'needs_adjudication')
                    if row['candidate_id'] in SHORT_RELEASE_BASELINE or row['candidate_id'] in WAVE2_BASELINE:
                        continue  # Separately covered by the short-release regression.
                    if row['candidate_id'] in self.wave4_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS:
                        self.assertEqual(candidate[1:], (None, None))
                        continue
                    self.assertTrue(SHORT_RELEASE_BASELINE.get(row['candidate_id'], {}).get('review_note', candidate[1]).startswith('Am Seitenbild geprüft;'))
                    self.assertTrue(candidate[2])
            for decision in run['decisions']:
                if decision['candidate_id'] in public_open:
                    self.assertEqual(decision['reason'], public_open[decision['candidate_id']])

    def test_sixth_batch_publishes_only_independently_checked_complete_blocks(self):
        run = next(x for x in json.loads((ROOT/'data/process_runs.json').read_text())['runs']
                   if x['batch_id'] == 'ocr-batch-006-100')
        rows = json.loads((ROOT/'data/ocr_batch_006_100_quote_audit.json').read_text())['entries']
        evidence = {x['id']: x for x in self.pre_evidence}
        self.assertEqual(len(rows), len(run['decisions']))
        self.assertEqual(len(rows), len({x['candidate_id'] for x in rows}))
        self.assertEqual([x['candidate_id'] for x in rows],
                         [x['candidate_id'] for x in run['decisions']])
        self.assertEqual({s: sum(x['decision'] == s for x in rows)
                          for s in ('evidence_ready', 'needs_adjudication', 'citation_only')},
                         {'evidence_ready': 74, 'needs_adjudication': 19, 'citation_only': 7})
        self.assertEqual(run['coordinator_corrections'], 8)
        self.assertEqual(run['independent_qc_items'], 100)
        with self.pre_db as db:
            for row, decision in zip(rows, run['decisions']):
                candidate = db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                                       (row['candidate_id'],)).fetchone()
                self.assertIsNotNone(candidate)
                self.assertEqual(row['qc'], 'adjust' if row['coordinator_correction'] else 'pass')
                if row['decision'] == 'evidence_ready':
                    entry = evidence[row['evidence_id']]
                    self.assertEqual(candidate, ('image_reviewed', None, None))
                    self.assertEqual(row['quote_sha256'], hashlib.sha256(entry['quote'].encode()).hexdigest())
                    self.assertEqual(row['page_refs'], entry['page_refs'])
                    self.assertTrue(set(row['quote_pages']).issubset(entry['page_refs']))
                    self.assertEqual(row['image_sha256'], {str(p): MANIFEST['pages'][p-1]['sha256']
                                                          for p in entry['page_refs']})
                else:
                    self.assertIsNone(row['evidence_id'])
                    wave2 = {x['candidate_id'] for x in json.loads(
                        (ROOT/'data/fast_quote_wave2.json').read_text())['entries']}
                    self.assertEqual(historical_status(row['candidate_id'], candidate[0]), 'image_reviewed' if row['candidate_id'] in wave2 | self.wave3_ids() | self.wave4_ids() | self.wave5_ids() | self.wave6_ids() | self.wave7_ids() | self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS else
                                     {'citation_only':'citation_checked', 'needs_adjudication':'needs_adjudication'}[row['decision']])
                    if row['candidate_id'] in SHORT_RELEASE_BASELINE or row['candidate_id'] in WAVE2_BASELINE:
                        continue  # This is its earlier state, before the short adjudication.
                    if row['candidate_id'] in wave2 | self.wave3_ids() | self.wave4_ids() | self.wave5_ids() | self.wave6_ids() | self.wave7_ids() | self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS:
                        self.assertEqual(candidate[1:], (None, None))
                        continue
                    self.assertTrue(candidate[1].startswith(
                        'Am Seitenbild geprüfte Belegzeile;' if row['decision']=='citation_only'
                        else 'Am Seitenbild geprüft;'))
                    self.assertEqual(decision['reason'], row['reason'])
                    self.assertNotIn('„', row['reason'])
                    self.assertTrue(candidate[2])
        kirchner = evidence['filing-p441-b309']
        self.assertEqual({x['beleg_number'] for x in kirchner['filing_citations']}, {'309','440'})
        kelch = evidence['ralf-kelch-video-facebook-2025-01-07']
        self.assertEqual(kelch['actors'][0]['role'], 'publisher')

    def test_eighth_batch_releases_only_editorially_approved_image_quotes(self):
        runs = {r['batch_id']:r for r in json.loads((ROOT/'data/process_runs.json').read_text())['runs']}
        run = runs['ocr-batch-008-300']
        second = runs['ocr-batch-008-300-release-2']
        second_audit = json.loads((ROOT/'data/ocr_batch_008_300_release_2_quote_audit.json').read_text())['entries']
        historical_audit = (ROOT/'data/ocr_batch_008_300_quote_audit.json').read_bytes()
        self.assertEqual(hashlib.sha256(historical_audit).hexdigest(),
                         'e6462b06e9c0affdfd8689b2b0559ef372f7009032d20f2807cba3b8c0cf55a5')
        audit = json.loads(historical_audit)
        evidence = {x['id']:x for x in self.pre_evidence}
        rows = audit['entries']
        self.assertEqual(len(rows), len({x['candidate_id'] for x in rows}))
        self.assertEqual(len(rows), run['selected_anchor_count'])
        self.assertEqual((run['visually_decided_count'], run['mechanically_audited_count'],
                          run['independent_image_qc_count']), (300, 300, 300))
        self.assertEqual(run['primary_sources_independently_verified'], 0)
        self.assertEqual(run['evidence_promoted'], 97)
        self.assertEqual(second['evidence_promoted'], 20)
        self.assertEqual(second['primary_sources_independently_verified'], 0)
        self.assertEqual(len(second_audit), len({x['candidate_id'] for x in second_audit}))
        self.assertEqual(len(second_audit), 20)
        self.assertEqual(dict(Counter(x['public_status'] for x in rows)),
                         {'image_reviewed':97,'citation_checked':78,'needs_adjudication':124,'rejected':1})
        delta = {x['candidate_id']:x for x in second_audit}
        cherry_delta = {x['candidate_id']:x for x in json.loads(
            (ROOT/'data/ocr_batch_008_300_release_3_quote_audit.json').read_text())['entries']}
        self.assertFalse(set(delta)&set(cherry_delta))
        with self.pre_db as db:
            for row in rows:
                status = db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                                    (row['candidate_id'],)).fetchone()
                if row['candidate_id'] in delta:
                    change = delta[row['candidate_id']]
                    self.assertEqual(row['public_status'], 'needs_adjudication')
                    self.assertIsNone(row['evidence_id'])
                    self.assertEqual((change['prior_public_status'],change['public_status']),
                                     ('needs_adjudication','image_reviewed'))
                    self.assertEqual((change['second_image_qc'],change['editorial_gate']),('pass','approve'))
                    self.assertFalse(change['primary_source_verified'])
                    self.assertEqual(status,("image_reviewed",None,None))
                    entry = evidence[change['evidence_id']]
                    self.assertEqual(change['quote_sha256'], hashlib.sha256(entry['quote'].encode()).hexdigest())
                    self.assertEqual(change['page_refs'],entry['page_refs'])
                    self.assertEqual(change['image_sha256_by_page'],
                                     {str(p):MANIFEST['pages'][p-1]['sha256'] for p in entry['page_refs']})
                    continue
                if row['candidate_id'] in cherry_delta:
                    change = cherry_delta[row['candidate_id']]
                    self.assertEqual((row['public_status'],row['evidence_id']),('needs_adjudication',None))
                    self.assertEqual((change['prior_public_status'],change['public_status']),
                                     ('needs_adjudication','image_reviewed'))
                    self.assertEqual(status,('image_reviewed',None,None))
                    continue
                wave = {x['candidate_id'] for x in json.loads(
                    (ROOT/'data/no_quote_promotion_wave1_release_audit.json').read_text())['entries']}
                wave |= {x['candidate_id'] for x in json.loads(
                    (ROOT/'data/fast_quote_wave2.json').read_text())['entries']}
                wave |= {x['candidate_id'] for x in json.loads(
                     (ROOT/'data/fast_quote_wave3.json').read_text())['entries']}
                wave |= self.wave4_ids()
                wave |= self.wave5_ids()
                wave |= self.wave6_ids()
                wave |= self.wave7_ids()
                wave |= self.wave8_ids()
                wave |= self.multiquote_ids()
                self.assertEqual(historical_status(row['candidate_id'], status[0]), 'image_reviewed' if row['candidate_id'] in wave | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS else row['public_status'], row['candidate_id'])
                self.assertEqual(row['evidence_id'] is not None, row['public_status']=='image_reviewed')
                if row['release_gate'] in ('hold','merge_existing'):
                    self.assertIsNone(row['evidence_id'])
                if row['first_decision']=='citation_only' and not row['second_qc']:
                    self.assertIsNone(row['evidence_id'])
                if row['evidence_id']:
                    self.assertEqual(row['public_status'], 'image_reviewed')
                    if row['second_qc']:
                        self.assertEqual(row['second_qc'], 'pass')
                    else:
                        self.assertEqual(row['independent_qc'], 'pass')
                    entry = evidence[row['evidence_id']]
                    self.assertEqual(row['quote_sha256'], hashlib.sha256(entry['quote'].encode()).hexdigest())
                    if row['evidence_id'] == 'filing-p218-b156':
                        self.assertEqual(row['page_refs'], [218])
                        self.assertEqual(entry['page_refs'], [57, 218])
                    else:
                        self.assertEqual(row['page_refs'], entry['page_refs'])
                    self.assertEqual(row['image_sha256_by_page'],
                                     {str(p): MANIFEST['pages'][p-1]['sha256'] for p in row['page_refs']})
                    self.assertEqual(status[1:], (None, None))
                else:
                    self.assertIsNone(row['quote_sha256'])
                    self.assertIsNone(row['page_refs'])
                    self.assertIsNone(row['image_sha256_by_page'])
                    if row['public_status'] in ('citation_checked', 'needs_adjudication'):
                        if row['candidate_id'] in SHORT_RELEASE_BASELINE or row['candidate_id'] in WAVE2_BASELINE:
                            continue  # Active post-adjudication status is checked in its own test.
                        if row['candidate_id'] in wave | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS:
                            self.assertEqual(status[1:], (None, None))
                        else:
                            self.assertTrue(status[1])
                            self.assertNotIn('„', status[1])
                            self.assertEqual(status[2], run['reviewed_on'])

    def test_seventh_batch_has_honest_statuses_and_single_existing_quote_merge(self):
        run = next(r for r in json.loads((ROOT/'data/process_runs.json').read_text())['runs']
                   if r['batch_id']=='ocr-batch-007-100-release')
        audit = json.loads((ROOT/'data/ocr_batch_007_100_quote_audit.json').read_text())['entries']
        evidence = {x['id']:x for x in self.pre_evidence}
        self.assertEqual(len(audit), len({x['candidate_id'] for x in audit}))
        self.assertEqual(len(audit), run['selected_anchor_count'])
        self.assertEqual((run['visually_decided_count'],run['mechanically_audited_count'],
                          run['independent_image_qc_count']), (100,100,100))
        self.assertEqual((run['new_evidence_entries'],run['merged_existing_citations'],
                          run['primary_sources_independently_verified']), (66,1,0))
        self.assertEqual(dict(Counter(x['public_status'] for x in audit)),
                         {'image_reviewed':67,'citation_checked':12,'needs_adjudication':21})
        self.assertEqual(sum(bool(x['new_evidence_entry']) for x in audit),66)
        merged = [x for x in audit if x['release_path']=='merge_existing']
        self.assertEqual(len(merged),1)
        self.assertEqual((merged[0]['candidate_id'],merged[0]['evidence_id']),
                         ('page-509-ref-804-01','filing-p291-b804'))
        self.assertEqual(evidence['filing-p291-b804']['page_refs'],[291,509])
        self.assertEqual([(x['viewer_page'],x['beleg_number']) for x in
                          evidence['filing-p291-b804']['filing_citations']],[(291,'804'),(509,'804')])
        cherry_delta = {x['candidate_id']:x for x in json.loads(
            (ROOT/'data/ocr_batch_007_100_cherry_pick_audit.json').read_text())['entries']}
        with self.pre_db as db:
            for row in audit:
                status = db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                                    (row['candidate_id'],)).fetchone()
                if row['candidate_id'] in cherry_delta:
                    change = cherry_delta[row['candidate_id']]
                    self.assertEqual((row['public_status'],row['evidence_id']),('needs_adjudication',None))
                    self.assertEqual((change['prior_public_status'],change['public_status']),
                                     ('needs_adjudication','image_reviewed'))
                    self.assertEqual(status,('image_reviewed',None,None))
                    continue
                self.assertEqual(status[0], 'image_reviewed' if row['candidate_id'] in self.wave5_ids() | self.wave6_ids() | self.wave7_ids() | self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS
                                 else row['public_status'])
                self.assertEqual(row['evidence_id'] is not None, row['public_status']=='image_reviewed')
                if row['evidence_id']:
                    self.assertIn(row['release_path'],('first_gate','second_gate_corrected','corrected_qc','merge_existing'))
                    e=evidence[row['evidence_id']]
                    self.assertEqual(row['quote_sha256'],hashlib.sha256(e['quote'].encode()).hexdigest())
                    self.assertEqual(row['page_refs'],e['page_refs'])
                    self.assertEqual(row['image_sha256_by_page'],
                                     {str(p):MANIFEST['pages'][p-1]['sha256'] for p in e['page_refs']})
                    self.assertEqual(status[1:],(None,None))
                else:
                    self.assertFalse(row['new_evidence_entry'])
                    self.assertIsNone(row['quote_sha256'])
                    self.assertIsNone(row['page_refs'])
                    if row['candidate_id'] in self.wave5_ids() | self.wave6_ids() | self.wave7_ids() | self.wave8_ids() | self.multiquote_ids() | self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS:
                        self.assertEqual(status[1:], (None, None))
                        continue
                    self.assertTrue(status[1]); self.assertNotIn('„',status[1])
                    self.assertEqual(status[2],run['reviewed_on'])

    def test_unapproved_ocr_notes_do_not_expose_private_review_details(self):
        candidates = json.loads((ROOT/'data/ocr_candidates.json').read_text())['entries']
        for row in candidates:
            if row['status']=='image_reviewed':
                self.assertIsNone(row.get('review_note'))
                continue
            note = row.get('review_note')
            if not note:
                continue
            self.assertNotIn('„',note,row['id'])
            self.assertNotIn('“',note,row['id'])
            self.assertNotIn('"',note,row['id'])
            self.assertNotIn('Entwurf',note,row['id'])
            self.assertNotIn('Zitat aus',note,row['id'])
            self.assertTrue(note.startswith(('Am Seitenbild geprüft;',
                                             'Am Seitenbild geprüft:',
                                             'Zweite Belegzeile: Weiterverbreitung ohne erneut abgedruckten Wortlaut.',
                                             'Am Seitenbild geprüfte Belegzeile;',
                                             'Schriftsatz-Bildprüfung:',
                                             'OCR-Anker verworfen;')),row['id'])

    def test_curated_cherry_pick_deltas_are_bound_to_approved_quotes(self):
        runs = {x['batch_id']:x for x in json.loads((ROOT/'data/process_runs.json').read_text())['runs']}
        eighth = json.loads((ROOT/'data/ocr_batch_008_300_release_3_quote_audit.json').read_text())['entries']
        seventh = json.loads((ROOT/'data/ocr_batch_007_100_cherry_pick_audit.json').read_text())['entries']
        evidence = {x['id']:x for x in self.pre_evidence}
        self.assertEqual((len(eighth),len(seventh)),(5,2))
        self.assertEqual(len({x['candidate_id'] for x in eighth+seventh}),7)
        self.assertEqual(runs['ocr-batch-008-300-release-3']['evidence_promoted'],5)
        self.assertEqual((runs['ocr-batch-007-100-cherry-pick']['new_evidence_entries'],
                          runs['ocr-batch-007-100-cherry-pick']['merged_existing_citations']),(1,1))
        self.assertEqual(sum(runs[x]['primary_sources_independently_verified'] for x in
                             ('ocr-batch-008-300-release-3','ocr-batch-007-100-cherry-pick')),0)
        self.assertEqual({x['candidate_id'] for x in eighth},
                         {'page-459-ref-445-02','page-460-ref-464-01','page-570-ref-195-03',
                          'page-572-ref-599-03','page-574-ref-809-03'})
        with self.pre_db as db:
            for row in eighth+seventh:
                entry=evidence[row['evidence_id']]
                self.assertEqual(db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                                            (row['candidate_id'],)).fetchone(),('image_reviewed',None,None))
                self.assertEqual((row['prior_public_status'],row['public_status']),
                                 ('needs_adjudication','image_reviewed'))
                self.assertEqual((row['second_image_qc'],row['editorial_gate']),('pass','approve'))
                self.assertEqual(row['quote_sha256'],hashlib.sha256(entry['quote'].encode()).hexdigest())
                self.assertEqual(row['approved_entry_sha256'],hashlib.sha256(json.dumps(
                    historical_entry(entry),sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest())
                self.assertFalse(row['primary_source_verified'])
                self.assertEqual(row['page_refs'],entry['page_refs'])
                self.assertEqual(row['image_sha256_by_page'],
                                 {str(p):MANIFEST['pages'][p-1]['sha256'] for p in entry['page_refs']})
                self.assertTrue(all(x['verification']=='filing_only' for x in entry['sources']))
        self.assertEqual({x['candidate_id'] for x in seventh},
                         {'page-538-ref-532-01','page-607-ref-337-02'})
        self.assertEqual(evidence['christian-wirth-x-2025-12-08']['page_refs'],[222,607])
        self.assertIsNone(evidence['christian-wirth-x-2025-12-08']['occurred_start'])
        self.assertIsNone(evidence['christian-wirth-x-2025-12-08']['occurred_end'])
        self.assertEqual(evidence['christian-wirth-x-2025-12-08']['date_precision'],'unknown')
        self.assertEqual(evidence['christian-wirth-x-2025-12-08']['sources'][0]['published_on'],'2025-12-08')
        self.assertEqual(evidence['renner-hersfeld-rotenburg-share-beleg-532']['date_precision'],'unknown')
        self.assertIsNone(evidence['renner-hersfeld-rotenburg-share-beleg-532']['occurred_start'])

    def test_batch_009_release_only_after_exact_image_qc_and_editorial_gate(self):
        rows = json.loads((ROOT/'data/ocr_batch_009_250_quote_audit.json').read_text())['entries']
        delta = {x['candidate_id'] for x in json.loads(
            (ROOT/'data/ocr_batch_009_250_followup_quote_audit.json').read_text())['entries']}
        self.assertEqual(len(rows),250)
        self.assertEqual(len({x['candidate_id'] for x in rows}),250)
        self.assertEqual(dict(Counter(x['public_status'] for x in rows)),
                         {'image_reviewed':86,'citation_checked':111,'needs_adjudication':53})
        evidence={x['id']:x for x in self.pre_evidence}
        run=next(x for x in json.loads((ROOT/'data/process_runs.json').read_text())['runs']
                 if x['batch_id']=='ocr-batch-009-250')
        self.assertEqual((run['visually_decided_count'],run['independent_image_qc_count'],
                          run['evidence_promoted'],run['primary_sources_independently_verified']),(250,250,86,0))
        with self.pre_db as db:
            for row in rows:
                c=db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                             (row['candidate_id'],)).fetchone()
                wave = {x['candidate_id'] for x in json.loads(
                    (ROOT/'data/no_quote_promotion_wave1_release_audit.json').read_text())['entries']}
                wave |= {x['candidate_id'] for x in json.loads(
                    (ROOT/'data/fast_quote_wave2.json').read_text())['entries']}
                wave |= {x['candidate_id'] for x in json.loads(
                     (ROOT/'data/fast_quote_wave3.json').read_text())['entries']}
                wave |= self.wave4_ids()
                wave |= self.wave5_ids()
                wave |= self.wave6_ids()
                wave |= self.wave7_ids()
                wave |= self.wave8_ids()
                wave |= self.multiquote_ids()
                self.assertEqual(historical_status(row['candidate_id'], c[0]), 'image_reviewed' if row['candidate_id'] in delta or row['candidate_id'] in wave or row['candidate_id'] in self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS else row['public_status'])
                if row['public_status']=='image_reviewed':
                    e=evidence[row['evidence_id']]
                    self.assertEqual(c[1:],(None,None))
                    self.assertEqual((row['second_image_qc'],row['editorial_gate']),('pass','approve'))
                    self.assertEqual(row['quote_sha256'],hashlib.sha256(e['quote'].encode()).hexdigest())
                    self.assertEqual(row['approved_entry_sha256'],hashlib.sha256(json.dumps(
                        {**e, 'actors': [{**a, 'name': 'Marie-Thérése Kaiser'} for a in e['actors']],
                         'sources': [{**source, 'title': 'Marie-Thérése Kaiser: Beleg 255 (beschreibender Titel)'}
                                     for source in e['sources']]} if e['id']=='filing-p399-b255' else historical_entry(e),
                        sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest())
                    self.assertEqual(row['page_refs'],e['page_refs'])
                    self.assertEqual(row['image_sha256_by_page'],
                                     {str(p):MANIFEST['pages'][p-1]['sha256'] for p in e['page_refs']})
                    self.assertTrue(all(s['verification']=='filing_only' for s in e['sources']))
                else:
                    self.assertIsNone(row['evidence_id'])
                    self.assertIsNone(row['quote_sha256'])
                    self.assertIsNone(row['approved_entry_sha256'])
                    self.assertIsNone(row['page_refs'])
                    self.assertIsNone(row['image_sha256_by_page'])
                    if row['candidate_id'] in SHORT_RELEASE_BASELINE or row['candidate_id'] in WAVE2_BASELINE:
                        continue  # Earlier release assertion; later status checked separately.
                    if row['candidate_id'] in delta or row['candidate_id'] in wave or row['candidate_id'] in self.wave10_ids() | self.wave11_ids() | self.final_ids() | self.adjudication_ids() | HOLD_RESCUE_IDS:
                        self.assertEqual(c[1:], (None, None))
                    else:
                        self.assertTrue(c[1] and c[2])
                        self.assertNotIn('„',c[1])

    def test_batch_009_followup_delta_is_exact_and_keeps_holds_private(self):
        rows = json.loads((ROOT/'data/ocr_batch_009_250_followup_quote_audit.json').read_text())['entries']
        evidence = {x['id']: x for x in self.pre_evidence}
        self.assertEqual(len(rows), 17)
        self.assertEqual(len({x['candidate_id'] for x in rows}), 17)
        self.assertEqual(len({x['evidence_id'] for x in rows}), 16)
        self.assertEqual({x['candidate_id'] for x in rows} &
                         {'page-615-ref-733-04','page-101-ref-401-03','page-161-ref-29-03'}, set())
        self.assertEqual({x['candidate_id'] for x in rows if x['release_path']=='linked_single_new_entry'},
                         {'page-160-ref-6-01','page-185-ref-6-03'})
        self.assertEqual(evidence['filing-p185-b6']['page_refs'], [160, 185])
        self.assertEqual(evidence['filing-p218-b156']['page_refs'], [57, 218])
        with self.pre_db as db:
            for row in rows:
                entry = evidence[row['evidence_id']]
                self.assertEqual(row['approved_entry_sha256'], hashlib.sha256(json.dumps(
                    entry, sort_keys=True, ensure_ascii=False, separators=(',',':')).encode()).hexdigest())
                self.assertEqual(db.execute('SELECT status FROM ocr_candidates WHERE id=?',
                                            (row['candidate_id'],)).fetchone()[0], 'image_reviewed')
            for cid in ('page-101-ref-401-03','page-161-ref-29-03'):
                self.assertEqual(db.execute('SELECT status FROM ocr_candidates WHERE id=?',
                                            (cid,)).fetchone()[0], 'needs_adjudication')

    def test_eighth_batch_keeps_post_publication_dates_out_of_event_facet(self):
        new = json.loads((ROOT/'data/ocr_batch_008_300_quote_audit.json').read_text())['entries']
        new += json.loads((ROOT/'data/ocr_batch_008_300_release_2_quote_audit.json').read_text())['entries']
        new += json.loads((ROOT/'data/ocr_batch_008_300_release_3_quote_audit.json').read_text())['entries']
        entries = {x['id']:x for x in json.loads((ROOT/'data/evidence.json').read_text())['entries']}
        social_posts = [entries[x['evidence_id']] for x in new if x['evidence_id']
                        and entries[x['evidence_id']]['sources'][0]['type']=='social-post']
        dated_events = [x['id'] for x in social_posts if x['occurred_start']]
        self.assertEqual(dated_events, ['filing-p99-b101'])
        self.assertIn('heute die Auflösung', entries['filing-p99-b101']['quote'])
        for entry in social_posts:
            if entry['id'] == 'filing-p99-b101':
                continue
            self.assertIsNone(entry['occurred_start'])
            self.assertIsNone(entry['occurred_end'])
            self.assertEqual((entry['date_precision'],entry['date_basis']), ('unknown','attributed_in_filing'))

    def test_patrick_heinz_quote_retains_context_across_page_break(self):
        evidence = json.loads((ROOT / 'data/evidence.json').read_text(encoding='utf-8'))
        entry = next(x for x in evidence['entries'] if x['id'] == 'patrick-heinz-westpol-2026-01-18')
        self.assertEqual(entry['page_refs'], [101, 102])
        self.assertEqual(entry['filing_citations'][0]['beleg_number'], '108')
        self.assertEqual(entry['filing_citations'][0]['viewer_page'], 102)
        self.assertTrue(entry['quote'].startswith('Alter Wein in neuen Schläuchen, könnte man fast sagen.'))
        self.assertIn('Die alte JA hat schon sehr, sehr gute Arbeit geleistet', entry['quote'])
        self.assertIn('Deutschland wird das genauso weitermachen. [...]. Ich gehe auch davon aus', entry['quote'])
        self.assertTrue(entry['quote'].endswith('wo wir darüberstehen können.'))
        self.assertIn('Seiten 101–102', entry['notes'])

    def test_all_originally_cross_page_entries_have_complete_quote_audit(self):
        evidence = json.loads((ROOT / 'data/evidence.json').read_text(encoding='utf-8'))
        audit = json.loads((ROOT / 'data/page_break_audit.json').read_text(encoding='utf-8'))
        entries = {x['id']: x for x in self.pre_evidence}
        mapped = {eid for row in self.recheck['entries'] for eid in row['entry_ids']}
        mapped.update(row['evidence_id'] for row in PILOT_ROWS)
        mapped.update(row['entry_id'] for row in json.loads((ROOT / 'data/discovery_release.json').read_text())['entries'])
        crossing = {e['id'] for e in evidence['entries'] if len(e['page_refs']) > 1}
        prior = {eid for eid, e in entries.items() if len(e['page_refs']) > 1}
        self.assertTrue(crossing - prior <= mapped, crossing - prior - mapped)
        rows = audit['entries']
        self.assertEqual(len(rows), len({x['id'] for x in rows}))
        self.assertEqual(len(rows), 38)
        new_crossing = {x['id'] for x in entries.values() if len(x['page_refs']) > 1} - {x['id'] for x in rows}
        eighth = json.loads((ROOT/'data/ocr_batch_008_300_quote_audit.json').read_text())['entries']
        seventh = json.loads((ROOT/'data/ocr_batch_007_100_quote_audit.json').read_text())['entries']
        eighth_delta = json.loads((ROOT/'data/ocr_batch_008_300_release_2_quote_audit.json').read_text())['entries']
        cherry_eighth = json.loads((ROOT/'data/ocr_batch_008_300_release_3_quote_audit.json').read_text())['entries']
        cherry_seventh = json.loads((ROOT/'data/ocr_batch_007_100_cherry_pick_audit.json').read_text())['entries']
        ninth = json.loads((ROOT/'data/ocr_batch_009_250_quote_audit.json').read_text())['entries']
        eighth_crossing = {x['evidence_id'] for x in eighth if x['evidence_id'] and len(x['page_refs']) > 1}
        eighth_crossing |= {x['evidence_id'] for x in eighth_delta if len(x['page_refs']) > 1}
        self.assertEqual(len(eighth_crossing), 7)
        cherry_crossing = {x['evidence_id'] for x in cherry_eighth+cherry_seventh if x['page_refs'] and len(x['page_refs']) > 1}
        ninth_crossing = {x['evidence_id'] for x in ninth if x['page_refs'] and len(x['page_refs']) > 1}
        self.assertEqual(len(ninth_crossing), 4)
        seventh_crossing = {x['evidence_id'] for x in seventh if x['new_evidence_entry'] and len(x['page_refs']) > 1}
        merged_crossing = {x['evidence_id'] for x in seventh if x['release_path']=='merge_existing' and len(x['page_refs']) > 1}
        followup = json.loads((ROOT/'data/ocr_batch_009_250_followup_quote_audit.json').read_text())['entries']
        followup_crossing = {x['evidence_id'] for x in followup if len(x['page_refs']) > 1}
        discovery = {r['entry_id'] for r in json.loads((ROOT/'data/page_discovery_242a_quote_audit.json').read_text())['entries']}
        rescued = {row['entry_id'] for row in json.loads((ROOT/'data/hold_rescue_release.json').read_text())['entries']}
        numbered = {row['entry_id'] for row in json.loads((ROOT/'data/page256_numbered_release.json').read_text())['entries']}
        parliamentary = {r['entry_id'] for r in json.loads((ROOT/'data/unnumbered_parliamentary_wave.json').read_text())['entries']}
        parliamentary |= {r['entry_id'] for r in json.loads((ROOT/'data/unnumbered_secondary_wave.json').read_text())['entries']}
        parliamentary |= {r['entry_id'] for r in json.loads((ROOT/'data/unnumbered_parliamentary_wave2.json').read_text())['entries']}
        self.assertEqual(new_crossing - parliamentary - rescued - numbered - {'filing-p429-b406'} - {eid for row in json.loads((ROOT/'data/adjudication_final_wave2.json').read_text())['entries'] for eid in row['entry_ids']} - {eid for row in json.loads((ROOT/'data/multiquote_pilot_release.json').read_text())['entries'] for eid in row['entry_ids']} - eighth_crossing - seventh_crossing - merged_crossing - cherry_crossing - ninth_crossing - followup_crossing - discovery - {eid for row in json.loads((ROOT/'data/adjudication_final_wave1.json').read_text())['entries'] for eid in row['entry_ids']} - {eid for row in json.loads((ROOT/'data/final_quote_leads_release.json').read_text())['entries'] for eid in row['entry_ids']} - {eid for row in json.loads((ROOT/'data/fast_quote_wave11.json').read_text())['entries'] for eid in row['entry_ids']} - {eid for row in json.loads((ROOT/'data/fast_quote_wave10.json').read_text())['entries'] for eid in row['entry_ids']} - {r['entry_id'] for r in json.loads((ROOT/'data/fast_quote_wave2.json').read_text())['entries']} - {r['entry_id'] for r in json.loads((ROOT/'data/fast_quote_wave3.json').read_text())['entries']} - {r['entry_id'] for r in json.loads((ROOT/'data/fast_quote_wave4.json').read_text())['entries']} - {r['entry_id'] for r in json.loads((ROOT/'data/fast_quote_wave5.json').read_text())['entries']} - {r['entry_id'] for r in json.loads((ROOT/'data/fast_quote_wave6.json').read_text())['entries']} - {r['entry_id'] for r in json.loads((ROOT/'data/fast_quote_wave7.json').read_text())['entries']} - {r['entry_id'] for r in json.loads((ROOT/'data/fast_quote_wave8.json').read_text())['entries']},
                         {'filing-p315-b74','christoph-grimm-facebook-2026-01-17',
                                        'christopher-droessler-facebook-2026-02-12','filing-p349-b87',
                                        'filing-p389-b185','filing-p395-b232','filing-p419-b112',
                                        'filing-p427-b451','filing-p436-b117','filing-p449-b375'})
        self.assertEqual(len(eighth_crossing), 7)
        self.assertEqual({status: sum(x['disposition'] == status for x in rows)
                          for status in ('full_block_confirmed', 'full_block_confirmed_after_recheck',
                                         'full_block_restored', 'full_block_expanded', 'excerpt_labeled')},
                         {'full_block_confirmed': 5, 'full_block_confirmed_after_recheck': 1,
                          'full_block_restored': 31, 'full_block_expanded': 1, 'excerpt_labeled': 0})
        for row in rows:
            entry = entries[row['id']]
            self.assertEqual(row['page_refs'], entry['page_refs'])
            self.assertNotIn('nicht vollständig wiedergegeben', entry['notes'])
            if row['disposition'] in ('full_block_restored', 'full_block_confirmed_after_recheck'):
                self.assertEqual(hashlib.sha256(entry['quote'].encode()).hexdigest(), row['quote_sha256'])
                self.assertTrue(set(row['quote_pages']).issubset(entry['page_refs']))
                self.assertGreaterEqual(entry['filing_citations'][0]['viewer_page'], max(row['quote_pages']))
                self.assertIn('Vollständiger diesem Beleg zugeordneter Zitatblock laut Schriftsatz', entry['notes'])
        self.assertEqual(entries['filing-p184-b174']['page_refs'], [182, 183, 184])
        self.assertGreater(len(entries['filing-p184-b174']['quote']), 8000)
        self.assertTrue(entries['filing-p265-b190']['quote'].startswith('Also mein sehnlichster Wunsch ist'))
        self.assertIn('wirtschaftlich an einem anderen Standpunkt', entries['filing-p265-b190']['quote'])
        self.assertIn('Lasst euch', entries['filing-p217-b39']['quote'])
        self.assertIn('[…]', entries['filing-p217-b39']['quote'])

    def test_single_page_quote_sample_restores_six_and_keeps_separate_phrases_separate(self):
        evidence = {x['id']: x for x in json.loads((ROOT/'data/evidence.json').read_text())['entries']}
        audit = json.loads((ROOT/'data/quote_completeness_sample.json').read_text())
        rows = audit['entries']
        self.assertEqual(audit['population_at_selection'], 87)
        self.assertEqual(len(rows), len({x['id'] for x in rows}))
        self.assertEqual(len(rows), 12)
        self.assertEqual({s: sum(x['disposition']==s for x in rows) for s in
                          ('full_block_restored','full_block_confirmed','separate_quotes_published')},
                         {'full_block_restored': 6, 'full_block_confirmed': 4,
                          'separate_quotes_published': 2})
        for row in rows:
            entry = evidence[row['id']]
            self.assertEqual(row['quote_sha256'], hashlib.sha256(entry['quote'].encode()).hexdigest())
            self.assertTrue(set(row['quote_pages']).issubset(entry['page_refs']))
            for other in row.get('additional_quote_ids', []):
                self.assertIn(other, evidence)
                self.assertNotEqual(entry['quote'], evidence[other]['quote'])
                self.assertEqual(entry['filing_citations'], evidence[other]['filing_citations'])
        self.assertIn('ist bestimmt nur eine böse Verschwörungstheorie!',
                      evidence['katrin-ebner-steiner-tweet-2026-01-02']['quote'])
        self.assertTrue(evidence['maximilian-krah-sezession-multiethnischer-staat-2025-06-18']['quote'].startswith(
            'Bei Einwanderungen aus Europa und Russland'))
        self.assertIn('[…] ', evidence['bjoern-hoecke-creuzburg-2025-02-01']['quote'])
        self.assertNotIn('das bisherige Zitat gehört zu Abschnitt (1)', evidence['filing-p198-b107']['notes'])
        self.assertEqual(evidence['filing-p216-b22-second-phrase']['quote'],
                         'Nigerianer, der die deutsche Staatsangehörigkeit hat')
        self.assertEqual(evidence['filing-p160-b130-graphic']['quote'], 'ABSCHIEBEN STATT EINBÜRGERN.')

    def test_every_published_quote_has_complete_image_audit(self):
        evidence = {x['id']: x for x in self.pre_evidence}
        crossing = json.loads((ROOT/'data/page_break_audit.json').read_text())['entries']
        sample = json.loads((ROOT/'data/quote_completeness_sample.json').read_text())['entries']
        remaining = json.loads((ROOT/'data/full_index_quote_audit.json').read_text())['entries']
        pilot = json.loads((ROOT/'data/ocr_batch_005_pilot10_quote_audit.json').read_text())['entries']
        sixth = json.loads((ROOT/'data/ocr_batch_006_100_quote_audit.json').read_text())['entries']
        eighth = json.loads((ROOT/'data/ocr_batch_008_300_quote_audit.json').read_text())['entries']
        eighth_delta = json.loads((ROOT/'data/ocr_batch_008_300_release_2_quote_audit.json').read_text())['entries']
        cherry_eighth = json.loads((ROOT/'data/ocr_batch_008_300_release_3_quote_audit.json').read_text())['entries']
        cherry_seventh = json.loads((ROOT/'data/ocr_batch_007_100_cherry_pick_audit.json').read_text())['entries']
        ninth = json.loads((ROOT/'data/ocr_batch_009_250_quote_audit.json').read_text())['entries']
        seventh = json.loads((ROOT/'data/ocr_batch_007_100_quote_audit.json').read_text())['entries']
        self.assertEqual(len(remaining), 75)
        self.assertEqual(sum(len(x.get('additional_quote_ids', [])) for x in remaining), 21)
        self.assertEqual({s: sum(x['disposition']==s for x in remaining) for s in
                          ('full_block_restored','full_block_restored_with_separate_quotes',
                           'full_block_confirmed','separate_quotes_published')},
                         {'full_block_restored':45, 'full_block_restored_with_separate_quotes':3,
                          'full_block_confirmed':21, 'separate_quotes_published':6})
        covered = [x['id'] for x in crossing + sample + remaining]
        covered += [extra for row in sample + remaining for extra in row.get('additional_quote_ids', [])]
        covered += [x['evidence_id'] for x in pilot if x['evidence_id']]
        covered += [x['evidence_id'] for x in sixth if x['evidence_id']]
        covered += [x['evidence_id'] for x in eighth if x['evidence_id']]
        covered += [x['evidence_id'] for x in eighth_delta]
        covered += [x['evidence_id'] for x in cherry_eighth]
        covered += [x['evidence_id'] for x in cherry_seventh if x['new_evidence_entry']]
        covered += [x['evidence_id'] for x in ninth if x['evidence_id']]
        followup = json.loads((ROOT/'data/ocr_batch_009_250_followup_quote_audit.json').read_text())['entries']
        covered += [x['evidence_id'] for x in followup if x['release_path'] != 'merge_existing'
                    and x['evidence_id'] != 'filing-p185-b6']
        covered.append('filing-p185-b6')
        covered += [x['evidence_id'] for x in seventh if x['new_evidence_entry']]
        self.assertEqual(len(covered), 518)  # historical audits remain untouched
        covered += [x['entry_id'] for x in json.loads((ROOT/'data/page_discovery_242a_quote_audit.json').read_text())['entries']]
        covered += [x['entry_id'] for x in json.loads((ROOT/'data/no_quote_promotion_wave1_release_audit.json').read_text())['entries']]
        self.assertEqual(len(covered), len(set(covered)))
        covered += [x['entry_id'] for x in json.loads((ROOT/'data/fast_quote_wave2.json').read_text())['entries']]
        covered += [x['entry_id'] for x in json.loads((ROOT/'data/fast_quote_wave3.json').read_text())['entries']]
        covered += [x['entry_id'] for x in json.loads((ROOT/'data/fast_quote_wave4.json').read_text())['entries']]
        covered += [x['entry_id'] for x in json.loads((ROOT/'data/fast_quote_wave5.json').read_text())['entries']]
        covered += [x['entry_id'] for x in json.loads((ROOT/'data/fast_quote_wave6.json').read_text())['entries']]
        covered += [x['entry_id'] for x in json.loads((ROOT/'data/fast_quote_wave7.json').read_text())['entries']]
        covered += list({x['entry_id'] for x in json.loads((ROOT/'data/fast_quote_wave8.json').read_text())['entries']})
        self.assertEqual(len(covered), len(set(covered)))
        covered += [eid for row in json.loads((ROOT/'data/multiquote_pilot_release.json').read_text())['entries'] for eid in row['entry_ids']]
        covered += [eid for row in json.loads((ROOT/'data/multiquote_wave9_release.json').read_text())['entries'] for eid in row['entry_ids']]
        covered += [eid for row in json.loads((ROOT/'data/fast_quote_wave10.json').read_text())['entries']
                    for eid in row['entry_ids'] if row.get('disposition') != 'already_covered']
        self.assertEqual(len(covered), 682)
        covered += [eid for row in json.loads((ROOT/'data/fast_quote_wave11.json').read_text())['entries']
                    for eid in row['entry_ids']]
        covered += [eid for row in json.loads((ROOT/'data/final_quote_leads_release.json').read_text())['entries'] for eid in row['entry_ids'] if row['disposition']=='new_findings']
        covered += [eid for row in json.loads((ROOT/'data/adjudication_final_wave1.json').read_text())['entries'] for eid in row['entry_ids']]
        covered += [eid for row in json.loads((ROOT/'data/adjudication_short_release.json').read_text())['entries']
                    if row['disposition']=='new_finding' for eid in row['entry_ids']]
        self.assertEqual(len(covered), 736)
        covered += [eid for row in json.loads((ROOT/'data/adjudication_final_wave2.json').read_text())['entries'] for eid in row['entry_ids']]
        self.assertEqual(len(covered), 743)
        covered += [row['entry_id'] for row in json.loads((ROOT/'data/hold_rescue_release.json').read_text())['entries']]
        self.assertEqual(len(covered), 745)  # historical release plus two rescues
        covered += [row['entry_id'] for row in json.loads((ROOT/'data/page256_numbered_release.json').read_text())['entries']]
        self.assertEqual(len(covered), 746)  # numbered historical coverage
        covered += [row['entry_id'] for row in json.loads((ROOT/'data/unnumbered_page_findings_release.json').read_text())['entries']]
        covered += [row['entry_id'] for row in json.loads((ROOT/'data/page428_numbered_release.json').read_text())['entries']]
        self.assertEqual(len(covered), 751)  # historical release
        covered += [row['entry_id'] for row in json.loads((ROOT/'data/unnumbered_parliamentary_wave.json').read_text())['entries']]
        covered += [row['entry_id'] for row in json.loads((ROOT/'data/page674_beleg355_release.json').read_text())['entries']]
        self.assertEqual(len(covered), 765)  # historical releases
        covered += [row['entry_id'] for row in json.loads((ROOT/'data/unnumbered_secondary_wave.json').read_text())['entries']]
        covered += [row['entry_id'] for row in json.loads((ROOT/'data/unnumbered_parliamentary_wave2.json').read_text())['entries']]
        self.assertEqual(len(covered), 780)
        self.assertEqual(set(covered), set(evidence))
        new_ids = [eid for row in self.recheck['entries'] if row['decision'] == 'new_findings'
                   for eid in row['entry_ids']]
        self.assertEqual(len(new_ids), 51)
        covered += new_ids
        self.assertEqual(len(covered), 831)
        covered.extend(PILOT_FINDINGS)
        covered.extend(r['entry_id'] for r in json.loads((ROOT / 'data/discovery_release.json').read_text())['entries'])
        self.assertEqual(len(covered), 1039)
        self.assertEqual(len(covered), len(set(covered)))
        self.assertEqual(set(covered), {e['id'] for e in json.loads((ROOT / 'data/evidence.json').read_text())['entries']})
        for row in remaining:
            self.assertIn(row['disposition'], ('full_block_confirmed', 'full_block_restored',
                                              'separate_quotes_published', 'full_block_restored_with_separate_quotes'))
            entry = evidence[row['id']]
            self.assertEqual(row['quote_sha256'], hashlib.sha256(entry['quote'].encode()).hexdigest())
            self.assertTrue(set(row['quote_pages']).issubset(entry['page_refs']))
            self.assertEqual(row['image_sha256'], {str(p): MANIFEST['pages'][p-1]['sha256']
                                                  for p in row['quote_pages']})
            self.assertEqual([x['id'] for x in row['additional_quote_details']], row['additional_quote_ids'])
            for extra_id in row.get('additional_quote_ids', []):
                extra = evidence[extra_id]
                detail = next(x for x in row['additional_quote_details'] if x['id'] == extra_id)
                self.assertEqual(entry['filing_citations'], extra['filing_citations'])
                self.assertNotEqual(entry['quote'], extra['quote'])
                self.assertEqual(detail['quote_sha256'], hashlib.sha256(extra['quote'].encode()).hexdigest())
                self.assertEqual(detail['quote_pages'], extra['page_refs'])
                self.assertEqual(detail['image_sha256'], {str(p): MANIFEST['pages'][p-1]['sha256']
                                                           for p in extra['page_refs']})
                self.assertEqual(detail['source_id'], extra['sources'][0]['id'])
        blex = evidence['blex-facebook-2026-07-15-stasi']
        self.assertTrue(blex['quote'].startswith('Noch viel problematischer wird das Ganze'))
        self.assertTrue(blex['quote'].endswith('Wir brauchen schließlich keine gesamtdeutsche Stasi.'))
        self.assertEqual(blex['filing_citations'][0]['beleg_number'], '244')
        gottschalk = evidence['kay-gottschalk-x-2025-11-21-separate-01']
        self.assertEqual(gottschalk['quote'], 'Ne, eigentlich ganz normal.')
        self.assertNotEqual(gottschalk['sources'][0]['id'], evidence['kay-gottschalk-x-2025-11-21']['sources'][0]['id'])
        self.assertIn('Nutzerkommentar', gottschalk['sources'][0]['title'])
        self.assertIsNone(gottschalk['sources'][0]['published_on'])
        self.assertIsNone(gottschalk['sources'][0]['accessed_on'])
        self.assertEqual(gottschalk['actors'][0]['role'], 'attributed_author')
        self.assertNotIn('afd-bayern-landtagswahlprogramm-2023-heimat-separate-14', evidence)
        self.assertEqual(len(pilot), 10)
        self.assertEqual({s: sum(x['decision']==s for x in pilot) for s in ('evidence_ready','needs_adjudication')},
                         {'evidence_ready': 6, 'needs_adjudication': 4})
        for row in pilot:
            self.assertEqual(row['image_sha256'], {str(p): MANIFEST['pages'][p-1]['sha256']
                                                  for p in row['page_refs']})
            if row['decision'] == 'evidence_ready':
                entry = evidence[row['evidence_id']]
                self.assertEqual(row['quote_sha256'], hashlib.sha256(entry['quote'].encode()).hexdigest())
                self.assertEqual(row['page_refs'], entry['page_refs'])
                self.assertTrue(set(row['quote_pages']).issubset(entry['page_refs']))
            else:
                self.assertIsNone(row['evidence_id'])
        self.assertEqual(evidence['filing-p315-b74']['page_refs'], [314,315])
        retweet = evidence['filing-p313-b215']
        self.assertEqual(retweet['page_refs'], [313])
        self.assertIsNone(retweet['sources'][0]['published_on'])
        self.assertEqual({a['id']:a['role'] for a in retweet['actors']},
                         {'lena-kotre':'attributed_author','torben-braga':'publisher'})

    def test_reviewed_entry_relations_and_draft_rejection(self):
        entry = {
            'id': 'test-entry', 'page_refs': [52, 53],
            'filing_citations': [{'collection': 'Testsammlung', 'collection_date': '2024-01-01', 'beleg_number': '7', 'viewer_page': 52}],
            'actors': [{'id': 'testperson', 'kind': 'person', 'name': 'Testperson', 'aliases': ['T. Person'], 'role': 'speaker'}],
            'topics': [{'id': 'migration', 'label': 'Migration'}],
            'sources': [{'id': 'test-source', 'type': 'speech', 'platform': 'YouTube', 'publisher_actor_id': 'testperson',
                         'title': 'Testrede', 'identifier': 'abc', 'url': None, 'archive_url': None,
                         'published_on': '2024-06-02', 'accessed_on': '2024-06-04', 'verification': 'filing_only'}],
            'occurred_start': '2024-06-02', 'occurred_end': '2024-06-02',
            'date_precision': 'day', 'date_basis': 'attributed_in_filing',
            'quote': 'Testzitat', 'claim_in_filing': 'Der Schriftsatz behauptet dies.',
            'editorial_assessment': None, 'verification_status': 'reviewed',
            'reviewer': 'Test-Review', 'notes': '',
        }
        with sqlite3.connect(':memory:') as db:
            self.assertEqual(populate(db, MANIFEST, {'schema_version': 2, 'entries': [entry]}
                                      ), 1)
            self.assertEqual(db.execute('SELECT page FROM evidence_pages ORDER BY page').fetchall(), [(52,), (53,)])
            self.assertEqual(db.execute('SELECT name FROM actors').fetchone()[0], 'Testperson')
            self.assertEqual(db.execute('SELECT platform FROM sources').fetchone()[0], 'YouTube')
            self.assertEqual(db.execute('SELECT beleg_number FROM filing_citations').fetchone()[0], '7')
        entry['verification_status'] = 'draft'
        with sqlite3.connect(':memory:') as db:
            with self.assertRaisesRegex(ValueError, 'Unreviewed entry'):
                populate(db, MANIFEST, {'schema_version': 2, 'entries': [entry]}
                         )

    def test_candidate_rejection_and_full_page_review_are_explicit(self):
        evidence = json.loads((ROOT / 'data/evidence.json').read_text())
        evidence['entries'] = [e for e in evidence['entries'] if e['id'] != 'filing-p505-b242a-brandner-video']
        candidates = json.loads((ROOT / 'data/ocr_candidates.json').read_text())
        wave1 = json.loads((ROOT / 'data/no_quote_promotion_wave1_release_audit.json').read_text())
        evidence['entries'] = [e for e in evidence['entries'] if e['id'] not in {r['entry_id'] for r in wave1['entries']}]
        candidates['entries'] = [c for c in candidates['entries'] if c['id'] not in {r['candidate_id'] for r in wave1['entries']}]
        inventory = json.loads((ROOT / 'data/ocr_inventory.json').read_text())
        first = candidates['entries'][0]
        candidates['entries'] = [first]  # isolate this synthetic candidate from the release dataset
        evidence['entries'] = []
        first['status'] = 'rejected'
        first['rejection_reason'] = 'OCR-Fehlzuordnung im Test'
        reviews = {'schema_version': 1, 'completed_pages': [
            {'page': 1, 'reviewer': 'Testreviewer', 'reviewed_on': '2026-12-15'}]}
        with sqlite3.connect(':memory:') as db:
            populate(db, MANIFEST, evidence, candidates, inventory, reviews)
            self.assertEqual(db.execute('SELECT indexed_ocr_count FROM page_progress WHERE page=?',
                                        (first['viewer_page'],)).fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT full_review_status FROM page_progress WHERE page=1').fetchone()[0], 'complete')
            self.assertEqual(db.execute('SELECT rejection_reason FROM ocr_candidates WHERE id=?',
                                        (first['id'],)).fetchone()[0], 'OCR-Fehlzuordnung im Test')
        first['status'] = 'image_reviewed'
        first.pop('rejection_reason')
        with sqlite3.connect(':memory:') as db:
            with self.assertRaisesRegex(ValueError, 'Promoted candidate without matching checked citation'):
                populate(db, MANIFEST, evidence, candidates, inventory, reviews)
        first['status'] = 'citation_checked'
        with sqlite3.connect(':memory:') as db:
            with self.assertRaisesRegex(ValueError, 'Intermediate image-review status needs a dated explanation'):
                populate(db, MANIFEST, evidence, candidates, inventory, reviews)
        first['review_note'] = 'Belegzeile am Bild gesehen; kein eigenständiges Zitat'
        first['reviewed_on'] = '2026-12-15'
        with sqlite3.connect(':memory:') as db:
            populate(db, MANIFEST, evidence, candidates, inventory, reviews)
            self.assertEqual(db.execute('SELECT indexed_ocr_count FROM page_progress WHERE page=?',
                                        (first['viewer_page'],)).fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT status FROM ocr_candidates WHERE id=?',
                                        (first['id'],)).fetchone()[0], 'citation_checked')

    def test_facets_and_date_semantics(self):
        uri = f'file:{ROOT / "data/afd.sqlite"}?mode=ro'
        with sqlite3.connect(uri, uri=True) as db:
            self.assertEqual(db.execute("""SELECT COUNT(*) FROM evidence e WHERE EXISTS (
                SELECT 1 FROM evidence_actors ea WHERE ea.evidence_id=e.id AND ea.actor_id='alice-weidel')""").fetchone()[0], 15)
            self.assertEqual(db.execute("""SELECT COUNT(*) FROM evidence e WHERE EXISTS (
                SELECT 1 FROM evidence_actors ea WHERE ea.evidence_id=e.id AND ea.actor_id='afd-kv-stendal')""").fetchone()[0], 1)
            self.assertEqual(db.execute("""SELECT COUNT(*) FROM evidence e WHERE EXISTS (
                SELECT 1 FROM evidence_sources es JOIN sources s ON s.id=es.source_id
                WHERE es.evidence_id=e.id AND s.platform='Facebook' AND s.type='social-post'
                AND s.published_on >= '2024-01-01')""").fetchone()[0], 295)
            self.assertEqual(db.execute("""SELECT COUNT(*) FROM evidence e WHERE EXISTS (
                SELECT 1 FROM evidence_sources es JOIN sources s ON s.id=es.source_id
                WHERE es.evidence_id=e.id AND s.published_on >= '2024-01-01')""").fetchone()[0], 858)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence WHERE occurred_start IS NULL').fetchone()[0], 779)

    def test_timeline_distribution_for_both_date_meanings(self):
        uri = f'file:{ROOT / "data/afd.sqlite"}?mode=ro'
        with sqlite3.connect(uri, uri=True) as db:
            source_year = """substr((SELECT MIN(s.published_on) FROM evidence_sources es
                JOIN sources s ON s.id=es.source_id WHERE es.evidence_id=e.id), 1, 4)"""
            source_rows = db.execute(f'SELECT {source_year} AS year, COUNT(*) FROM evidence e GROUP BY year').fetchall()
            event_rows = db.execute("""SELECT substr(e.occurred_start, 1, 4) AS year, COUNT(*)
                FROM evidence e GROUP BY year""").fetchall()
            self.assertEqual(dict(source_rows), {None: 113, '2017': 1, '2019': 1, '2021': 2, '2022': 14, '2023': 50, '2024': 111, '2025': 539, '2026': 208})
            self.assertEqual(dict(event_rows), {None: 779, '2022': 12, '2023': 21, '2024': 52, '2025': 116, '2026': 59})
            self.assertEqual(sum(count for _, count in source_rows), 1039)
            self.assertEqual(sum(count for _, count in event_rows), 1039)

    def test_candidate_anchor_is_not_an_attributed_evidence_claim(self):
        page = MANIFEST['pages'][51]
        text = 'Kontext mit OCR-Fehlern. Beleg Nr. 121: Quelle A. Beleg Nr. 121: siehe oben.'
        rows = list(candidates_for_page(52, text, page))
        self.assertEqual(len(rows), 2)
        self.assertEqual([r['id'] for r in rows], ['page-052-ref-121-01', 'page-052-ref-121-02'])
        self.assertTrue(all(r['status'] == 'unreviewed_ocr_candidate' for r in rows))
        self.assertTrue(all(r['image_sha256'] == page['sha256'] for r in rows))
        self.assertTrue(all('people' not in r and 'claim_in_filing' not in r for r in rows))


if __name__ == '__main__':
    unittest.main()

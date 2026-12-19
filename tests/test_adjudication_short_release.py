from filing_history import before_recheck_candidates, before_recheck_evidence
"""Active short-adjudication release, independently of private working files."""
import hashlib
import json
from pathlib import Path
import sqlite3
import unittest

from short_release_baseline import SHORT_RELEASE_BASELINE
from wave2_baseline import before_wave2

ROOT = Path(__file__).resolve().parents[1]
NOTE = ('Dieselbe Rede ist auf S. 174 zusätzlich mit Beleg 137 '
        '(Transkript desselben Videos) nachgewiesen; keine zweite Aussage.')
PRIOR_NOTES = ('Abgegrenzter erster Redeblock S. 174 ab 5:54:20, Video- und '
               'Transkriptbeleg dort geprüft; separate Fragmente und wiederholte '
               'Belegzeilen S. 175 nicht angehängt. Originalvideo, Transkript '
               'und Sprecheridentität nicht unabhängig geprüft.')


def digest(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


class ShortReleaseTests(unittest.TestCase):
    def test_exact_public_mapping_and_preserved_rows(self):
        data = ROOT / 'data'
        release = json.loads((data / 'adjudication_short_release.json').read_text())
        entries = before_recheck_evidence(json.loads((data / 'evidence.json').read_text())['entries'])
        ledger = before_recheck_candidates(json.loads((data / 'ocr_candidates.json').read_text())['entries'])
        by_id = {e['id']: e for e in entries}
        candidates = {c['id']: c for c in ledger}
        promoted = release['entries']
        noquote = release['not_quote_in_filing']
        holds = release['holds']
        all_ids = [r['candidate_id'] for group in (promoted, noquote, holds) for r in group]
        self.assertEqual((len(promoted), len(noquote), len(holds), len(set(all_ids))), (5, 18, 2, 25))
        self.assertEqual([r['disposition'] for r in promoted], ['new_finding'] * 4 + ['existing_finding_citation_added'])
        self.assertEqual([r['candidate_id'] for r in promoted],
                         ['page-572-ref-607-04', 'page-405-ref-225-01',
                          'page-639-ref-278-02', 'page-221-ref-44-02', 'page-174-ref-137-03'])
        self.assertEqual({r['candidate_id'] for r in holds},
                         {'page-637-ref-274-05', 'page-583-ref-710-02'})
        self.assertEqual(len(entries), 831)
        self.assertEqual([e['id'] for e in entries[732:736]],
                         [r['entry_ids'][0] for r in promoted[:4]])
        self.assertEqual(digest([e for e in entries[:736] if e['id'] != 'filing-p174-b136' and e['id'] not in
                                 {r['entry_ids'][0] for r in promoted[:4]}]),
                         'e0433fde9ea5c90b43a0ecb7f64cebb001da01bdca00a84b01942634433ca1e4')
        prior_candidates = [before_wave2(c) for c in ledger if c['id'] not in set(all_ids) | {'page-429-ref-406-01', 'page-674-ref-355-02'}]
        from test_database import HOLD_RESCUE_BASELINE
        for candidate in prior_candidates:
            candidate.update(HOLD_RESCUE_BASELINE.get(candidate['id'], {}))
        self.assertEqual(digest(prior_candidates),
                         'ff29f2acb5c4a34860b7fc43505693a4b6513a9d78c7c939eba0dd3428c2509e')
        unchanged_release_rows = [c for c in ledger if c['id'] in all_ids and c['id'] not in SHORT_RELEASE_BASELINE]
        self.assertEqual(len(unchanged_release_rows), 14)
        self.assertEqual(digest(unchanged_release_rows),
                         '6e9afade1a4a697e35a7b10a7f1ffe6bf19a62f5292a1405a49cea9c5598f500')
        self.assertNotIn('"quote"', json.dumps(release))
        self.assertNotIn('local/', json.dumps(release))
        for row in promoted:
            candidate = candidates[row['candidate_id']]
            self.assertEqual((candidate['status'], candidate.get('review_note'), candidate.get('reviewed_on')),
                             ('image_reviewed', None, None))
            for entry_id in row['entry_ids']:
                self.assertIn(entry_id, by_id)
        for entry in entries[732:736]:
            self.assertTrue(all(source['verification'] == 'filing_only' for source in entry['sources']))
        self.assertEqual(by_id['filing-p572-b607']['quote'], 'Kim Jong Ebling')
        self.assertNotEqual(by_id['filing-p221-b44-carlson-weiss-story']['sources'][0]['id'],
                            by_id['filing-p232-b77']['sources'][0]['id'])
        self.assertEqual(by_id['filing-p221-b44-carlson-weiss-story']['quote'],
                         by_id['filing-p232-b77']['quote'])
        original = by_id['filing-p174-b136']
        self.assertEqual(original['notes'], PRIOR_NOTES + ' ' + NOTE)
        self.assertEqual(original['filing_citations'], [
            {'collection': 'Belegkonvolut', 'collection_date': '2026-11-27',
             'beleg_number': number, 'viewer_page': 174} for number in ('136', '137')])
        self.assertEqual(release['existing_citation_correction']['added_citation'], original['filing_citations'][1])
        self.assertEqual(release['existing_citation_correction']['note'], NOTE)
        self.assertEqual({r['candidate_id'] for r in noquote if r['candidate_id'] in SHORT_RELEASE_BASELINE},
                         {cid for cid, row in SHORT_RELEASE_BASELINE.items() if row['status'] == 'needs_adjudication'}
                         - {r['candidate_id'] for r in promoted})
        for row in noquote:
            candidate = candidates[row['candidate_id']]
            self.assertEqual(candidate['status'], 'citation_checked')
            if row['candidate_id'] in SHORT_RELEASE_BASELINE:
                self.assertEqual(candidate['reviewed_on'], SHORT_RELEASE_BASELINE[row['candidate_id']]['reviewed_on'])
                self.assertIn('kein eigenständiges vollständiges Druckzitat', candidate['review_note'])
                self.assertIn('Originalquelle', candidate['review_note'])
        for row in holds:
            candidate = candidates[row['candidate_id']]
            self.assertEqual(candidate['status'], 'citation_checked' if row['candidate_id'] ==
                             'page-637-ref-274-05' else 'needs_adjudication')
            self.assertNotIn(row['candidate_id'], SHORT_RELEASE_BASELINE)

    def test_sqlite_exact_ids_and_counts(self):
        release = json.loads((ROOT / 'data/adjudication_short_release.json').read_text())
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 1019)
            self.assertEqual(dict(db.execute('SELECT status,COUNT(*) FROM ocr_candidates GROUP BY status')),
                             {'citation_checked': 198,
                              'needs_adjudication': 17, 'image_reviewed': 815, 'rejected': 2})
            self.assertEqual(db.execute("SELECT viewer_page, beleg_number FROM filing_citations WHERE evidence_id='filing-p174-b136' ORDER BY viewer_page, beleg_number").fetchall(),
                             [(174, '136'), (174, '137'), (175, '136'), (175, '137')])
            for row in release['entries']:
                self.assertEqual(db.execute('SELECT status FROM ocr_candidates WHERE id=?',
                                            (row['candidate_id'],)).fetchone(), ('image_reviewed',))
                for entry_id in row['entry_ids']:
                    self.assertIsNotNone(db.execute('SELECT quote FROM evidence WHERE id=?', (entry_id,)).fetchone())


if __name__ == '__main__':
    unittest.main()

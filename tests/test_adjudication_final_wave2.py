from filing_history import before_recheck_candidates, before_recheck_evidence
"""Public-only regression for the seven-finding adjudication release."""
import hashlib
import json
from pathlib import Path
import sqlite3
import unittest

from wave2_baseline import WAVE2_BASELINE
from test_database import HOLD_RESCUE_BASELINE, HOLD_RESCUE_IDS

ROOT = Path(__file__).resolve().parents[1]
READY = {'page-079-ref-23-01', 'page-231-ref-62-02', 'page-353-ref-84-01',
         'page-354-ref-394-01', 'page-449-ref-486-05', 'page-157-ref-99-02',
         'page-313-ref-79-02'}
NO_QUOTE = {'page-259-ref-182-03', 'page-353-ref-260-02', 'page-393-ref-384-02'}


def digest(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


class AdjudicationWave2Tests(unittest.TestCase):
    def test_exact_mapping_and_unchanged_public_baseline(self):
        data = ROOT / 'data'
        release_text = (data / 'adjudication_final_wave2.json').read_text(encoding='utf-8')
        release = json.loads(release_text)
        evidence = before_recheck_evidence(json.loads((data / 'evidence.json').read_text())['entries'])
        candidates = before_recheck_candidates(json.loads((data / 'ocr_candidates.json').read_text())['entries'])
        by_id = {row['id']: row for row in candidates}
        mapped = release['entries']
        no_quote = release['not_quote_in_filing']
        holds = release['holds']
        self.assertEqual((len(mapped), len(no_quote), len(holds)), (7, 3, 17))
        self.assertEqual({row['candidate_id'] for row in mapped}, READY)
        self.assertEqual({row['candidate_id'] for row in no_quote}, NO_QUOTE)
        all_ids = [r['candidate_id'] for group in (mapped, no_quote, holds) for r in group]
        self.assertEqual(len(set(all_ids)), 27)
        self.assertEqual(len(candidates), 942)
        self.assertNotIn('local/', release_text)
        self.assertNotIn('"quote"', release_text)
        self.assertEqual(len(evidence), 831)
        self.assertEqual(digest(evidence[:736]),
                         'a9701fe00fc6572d159fac20f35485c8ce3eec1b9c88e1ed47f0b6ff3bdd7127')
        prior_candidates = [dict(row) for row in candidates if row['id'] not in READY | {'page-353-ref-260-02', 'page-429-ref-406-01', 'page-674-ref-355-02'}]
        for candidate in prior_candidates:
            candidate.update(HOLD_RESCUE_BASELINE.get(candidate['id'], {}))
        self.assertEqual(digest(prior_candidates),
                         '794b4dbf180af1e309f422b7675bd042e37e7fbc6b1c84721f7605d309c65bbf')
        new_ids = [row['entry_ids'][0] for row in mapped]
        self.assertEqual(new_ids, [row['id'] for row in evidence[736:743]])
        self.assertEqual(len(set(new_ids)), 7)
        for row, entry in zip(mapped, evidence[736:743]):
            self.assertEqual(len(row['entry_ids']), 1)
            self.assertEqual(by_id[row['candidate_id']]['status'], 'image_reviewed')
            self.assertNotIn('review_note', by_id[row['candidate_id']])
            self.assertNotIn('reviewed_on', by_id[row['candidate_id']])
            self.assertEqual(entry['reviewer'], 'Schriftsatzbild geprüft')
            self.assertTrue(all(source['verification'] == 'filing_only' for source in entry['sources']))
            self.assertNotIn('QC', entry['notes'])
            self.assertNotIn('Entwurf', entry['notes'])
        for row in holds:
            if row['candidate_id'] not in HOLD_RESCUE_IDS:
                self.assertNotEqual(by_id[row['candidate_id']]['status'], 'image_reviewed')
        self.assertEqual(by_id['page-257-ref-176-02']['status'], 'needs_adjudication')
        self.assertEqual(by_id['page-353-ref-260-02']['status'], 'citation_checked')
        self.assertEqual(by_id['page-353-ref-260-02']['reviewed_on'],
                         WAVE2_BASELINE['page-353-ref-260-02']['reviewed_on'])
        self.assertIn('kein eigenständiges vollständiges Druckzitat',
                      by_id['page-353-ref-260-02']['review_note'])
        for candidate_id in NO_QUOTE - {'page-353-ref-260-02'}:
            self.assertEqual(by_id[candidate_id]['status'], 'citation_checked')
        for candidate_id, printed, published in (
                ('page-157-ref-99-02', '15.04.2025', '2025-10-10'),
                ('page-313-ref-79-02', '09.02.2025', '2025-07-20')):
            entry_id = next(r['entry_ids'][0] for r in mapped if r['candidate_id'] == candidate_id)
            entry = next(r for r in evidence[736:743] if r['id'] == entry_id)
            self.assertEqual(entry['sources'][0]['published_on'], published)
            self.assertIsNone(entry['sources'][0]['accessed_on'])
            self.assertIn(printed, entry['notes'])
            self.assertIn('Kein Ersatzdatum geschätzt.', entry['notes'])

    def test_sqlite_export(self):
        release = json.loads((ROOT / 'data/adjudication_final_wave2.json').read_text())
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 1042)
            self.assertEqual(dict(db.execute('SELECT status,COUNT(*) FROM ocr_candidates GROUP BY status')),
                             {'citation_checked': 198,
                              'needs_adjudication': 17, 'image_reviewed': 828, 'rejected': 2})
            for row in release['entries']:
                self.assertEqual(db.execute('SELECT status FROM ocr_candidates WHERE id=?',
                                            (row['candidate_id'],)).fetchone(), ('image_reviewed',))
                self.assertIsNotNone(db.execute('SELECT id FROM evidence WHERE id=?',
                                                (row['entry_ids'][0],)).fetchone())

"""Recovered raw OCR ID, one distinct Beleg 355, and secondary source limits."""
import collections
import hashlib
import json
from pathlib import Path
import sqlite3
import unittest

DATA = Path(__file__).resolve().parents[1] / 'data'
RAW = DATA.parent / 'local/candidates.jsonl'
ID = 'page-674-ref-355-02'
ENTRY = 'filing-p674-b355'


def load(name):
    return json.loads((DATA / f'{name}.json').read_text(encoding='utf-8'))


class Beleg355ReleaseTests(unittest.TestCase):
    def test_exact_raw_anchor_and_distinct_source(self):
        ledger = load('ocr_candidates')['entries']
        evidence = load('evidence')['entries']
        row, = load('page674_beleg355_release')['entries']
        candidate, = (c for c in ledger if c['id'] == ID)
        entry, = (e for e in evidence if e['id'] == ENTRY)
        manifest = load('pages')['pages'][673]['sha256']
        self.assertEqual((row['candidate_id'], row['entry_id'], row['raw_ordinal']), (ID, ENTRY, 1115))
        self.assertEqual((candidate['viewer_page'], candidate['beleg_number'], candidate['status']),
                         (674, '355', 'image_reviewed'))
        self.assertEqual(row['image_sha256_by_page'], {'674': manifest})
        self.assertEqual(candidate['image_sha256'], manifest)
        self.assertEqual(entry['page_refs'], [674])
        self.assertEqual([(c['viewer_page'], c['beleg_number']) for c in entry['filing_citations']], [(674, '355')])
        self.assertEqual(row['quote_sha256'], hashlib.sha256(entry['quote'].encode()).hexdigest())
        self.assertNotIn(entry['quote'], json.dumps(load('page674_beleg355_release'), ensure_ascii=False))
        self.assertEqual([(a['id'], a['role']) for a in entry['actors']],
                         [('tomio-okamura', 'speaker'), ('irozhlas', 'publisher')])
        self.assertEqual(entry['sources'][0]['verification'], 'filing_only')
        self.assertEqual(entry['sources'][0]['type'], 'press')
        self.assertEqual(entry['sources'][0]['publisher_actor_id'], 'irozhlas')
        self.assertEqual(len([e for e in evidence if e['quote'] == entry['quote']]), 1)
        self.assertEqual(len([e for e in evidence if any(c['viewer_page'] == 674 and c['beleg_number'] == '355'
                                                  for c in e['filing_citations'])]), 1)
        self.assertEqual(len({c['id'] for c in ledger}), len(ledger))
        self.assertEqual({c['beleg_number']: c['id'] for c in ledger if c['viewer_page'] == 674},
                         {'354': 'page-674-ref-354-01', '355': ID, '356': 'page-674-ref-356-03'})
        if RAW.exists():
            with RAW.open(encoding='utf-8') as stream:
                matches = [(i, json.loads(line)) for i, line in enumerate(stream, 1)
                           if json.loads(line)['id'] == ID]
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0][0], row['raw_ordinal'])
            self.assertEqual(matches[0][1]['image_sha256'], manifest)

    def test_sqlite_export(self):
        with sqlite3.connect(f'file:{DATA / "afd.sqlite"}?mode=ro', uri=True) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 771)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM ocr_candidates').fetchone()[0], 942)
            self.assertEqual(dict(db.execute('SELECT status,COUNT(*) FROM ocr_candidates GROUP BY status')),
                             {'image_reviewed': 669, 'citation_checked': 231, 'needs_adjudication': 38,
                              'ocr_unverified': 2, 'rejected': 2})
            self.assertEqual(db.execute('SELECT status,viewer_page,beleg_number FROM ocr_candidates WHERE id=?',
                                        (ID,)).fetchone(), ('image_reviewed', 674, '355'))
            self.assertEqual(db.execute('SELECT page FROM evidence_pages WHERE evidence_id=?', (ENTRY,)).fetchall(), [(674,)])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM page_discovery_scans').fetchone()[0], 50)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM page_single_read_sightings').fetchone()[0], 40)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM page_progress WHERE full_review_status='complete'").fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()

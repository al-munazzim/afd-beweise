"""One image-discovered numbered finding; no additional OCR anchor or primary check."""
import collections
import hashlib
import json
from pathlib import Path
import sqlite3
import unittest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
ENTRY_ID = 'filing-p256-b175-pull-faktoren'
CANDIDATE_ID = 'page-257-ref-175-01'


def load(name):
    return json.loads((DATA / f'{name}.json').read_text(encoding='utf-8'))


class Page256NumberedReleaseTests(unittest.TestCase):
    def test_exact_quote_free_mapping_and_source_identity(self):
        release = load('page256_numbered_release')
        text = (DATA / 'page256_numbered_release.json').read_text(encoding='utf-8')
        self.assertNotIn('"quote"', text)
        self.assertNotIn('local/', text)
        self.assertEqual(release['original_source_verification'], 'filing_only')
        self.assertEqual(len(release['entries']), 1)
        row = release['entries'][0]
        self.assertEqual((row['entry_id'], row['candidate_id'], row['citation_page'],
                          row['beleg_number'], row['page_refs']),
                         (ENTRY_ID, CANDIDATE_ID, 257, '175', [256, 257]))
        evidence = load('evidence')['entries']
        self.assertEqual(len(evidence), 780)
        self.assertEqual(evidence[745]['id'], ENTRY_ID)
        self.assertEqual(len({entry['id'] for entry in evidence}), len(evidence))
        entry = evidence[745]
        existing = next(item for item in evidence[:745] if item['id'] == 'filing-p257-b175')
        self.assertEqual(entry['sources'], existing['sources'])
        self.assertEqual(entry['sources'][0]['verification'], 'filing_only')
        self.assertEqual(entry['filing_citations'], existing['filing_citations'])
        self.assertNotEqual(entry['quote'], existing['quote'])
        self.assertEqual(sum(item['quote'] == entry['quote'] for item in evidence), 1)
        self.assertEqual(hashlib.sha256(entry['quote'].encode()).hexdigest(), row['quote_sha256'])
        self.assertEqual(entry['page_refs'], row['page_refs'])
        pages = {p['page']: p['sha256'] for p in load('pages')['pages']}
        self.assertEqual(row['image_sha256_by_page'],
                         {str(p): pages[p] for p in row['image_pages']})
        candidates = load('ocr_candidates')['entries']
        self.assertEqual(len(candidates), 942)
        self.assertFalse(any(c['viewer_page'] == 256 for c in candidates))
        self.assertEqual([(c['id'], c['status']) for c in candidates
                          if c['viewer_page'] == 257 and c['beleg_number'] == '175'],
                         [(CANDIDATE_ID, 'image_reviewed')])

    def test_shipped_database(self):
        with sqlite3.connect(f'file:{DATA / "afd.sqlite"}?mode=ro', uri=True) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 780)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM ocr_candidates').fetchone()[0], 942)
            self.assertEqual(db.execute('SELECT status FROM ocr_candidates WHERE id=?',
                                        (CANDIDATE_ID,)).fetchone(), ('image_reviewed',))
            entry = next(item for item in load('evidence')['entries'] if item['id'] == ENTRY_ID)
            self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?',
                                        (ENTRY_ID,)).fetchone(), (entry['quote'],))
            self.assertEqual(collections.Counter(dict(db.execute(
                'SELECT status, COUNT(*) FROM ocr_candidates GROUP BY status'))),
                collections.Counter({'image_reviewed': 669, 'citation_checked': 231,
                                     'needs_adjudication': 38, 'ocr_unverified': 2, 'rejected': 2}))


if __name__ == '__main__':
    unittest.main()

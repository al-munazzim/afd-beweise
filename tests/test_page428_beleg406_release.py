"""The recovered raw OCR ID and the distinct printed Beleg 406."""
import collections
import hashlib
import json
from pathlib import Path
import sqlite3
import unittest

DATA = Path(__file__).resolve().parents[1] / 'data'
RAW = DATA.parent / 'local/candidates.jsonl'
ID = 'page-429-ref-406-01'
ENTRY = 'filing-p429-b406'


def load(name):
    return json.loads((DATA / f'{name}.json').read_text(encoding='utf-8'))


class Page428Beleg406ReleaseTests(unittest.TestCase):
    def test_exact_raw_id_is_promoted_once_without_sibling_or_actor_confusion(self):
        candidates = load('ocr_candidates')['entries']
        entries = load('evidence')['entries']
        manifest = {r['page']: r['sha256'] for r in load('pages')['pages']}
        release = load('page428_numbered_release')
        row, = release['entries']
        self.assertEqual(len([c for c in candidates if c['id'] == ID]), 1)
        candidate, = (c for c in candidates if c['id'] == ID)
        evidence, = (e for e in entries if e['id'] == ENTRY)
        self.assertEqual((candidate['viewer_page'], candidate['beleg_number'], candidate['status']),
                         (429, '406', 'image_reviewed'))
        self.assertEqual(candidate['image_sha256'], manifest[429])
        self.assertEqual(candidate['batch_id'], 'ocr-recovered-p429-b406-20261217')
        self.assertNotIn('Erdoğan', json.dumps(evidence, ensure_ascii=False))
        self.assertEqual(evidence['page_refs'], [428, 429])
        self.assertEqual(evidence['actors'][0]['id'], 'afd-berlin')
        self.assertEqual(evidence['sources'][0]['verification'], 'filing_only')
        self.assertEqual([(c['viewer_page'], c['beleg_number']) for c in evidence['filing_citations']], [(429, '406')])
        self.assertEqual((row['candidate_id'], row['entry_id'], row['raw_ordinal']), (ID, ENTRY, 659))
        self.assertEqual(row['image_sha256_by_page'], {str(p): manifest[p] for p in (428, 429)})
        self.assertEqual(row['quote_sha256'], hashlib.sha256(evidence['quote'].encode()).hexdigest())
        self.assertNotIn('"quote"', json.dumps(release))
        self.assertEqual(len([e for e in entries if any(c['beleg_number'] == '406' for c in e['filing_citations'])]), 1)
        self.assertEqual(len({c['id'] for c in candidates}), len(candidates))
        if RAW.exists():
            with RAW.open(encoding='utf-8') as stream:
                matches = [(i, record) for i, line in enumerate(stream, 1)
                           if (record := json.loads(line))['id'] == ID]
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0][0], row['raw_ordinal'])
            self.assertEqual(matches[0][1]['image_sha256'], candidate['image_sha256'])

    def test_database_contains_recovered_anchor_and_quote_and_preserves_sightings(self):
        with sqlite3.connect(f'file:{DATA / "afd.sqlite"}?mode=ro', uri=True) as db:
            self.assertEqual(db.execute('SELECT status,viewer_page,beleg_number FROM ocr_candidates WHERE id=?', (ID,)).fetchone(),
                             ('image_reviewed', 429, '406'))
            self.assertEqual(db.execute('SELECT page FROM evidence_pages WHERE evidence_id=? ORDER BY page', (ENTRY,)).fetchall(), [(428,), (429,)])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 780)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM ocr_candidates').fetchone()[0], 942)
            self.assertEqual(dict(db.execute('SELECT status,COUNT(*) FROM ocr_candidates GROUP BY status')),
                             {'image_reviewed': 669, 'citation_checked': 231, 'needs_adjudication': 38, 'ocr_unverified': 2, 'rejected': 2})
            self.assertEqual(db.execute('SELECT COUNT(*) FROM page_single_read_sightings').fetchone()[0], 40)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM page_discovery_scans').fetchone()[0], 50)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM page_progress WHERE full_review_status='complete'").fetchone()[0], 0)
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

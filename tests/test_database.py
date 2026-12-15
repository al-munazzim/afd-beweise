import json
from pathlib import Path
import sqlite3
import unittest

from scripts.build_database import populate
from scripts.extract_candidates import candidates_for_page

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / 'data/pages.json').read_text(encoding='utf-8'))


class DatabaseTests(unittest.TestCase):
    def test_committed_database_matches_source_and_has_no_unreviewed_content(self):
        uri = f'file:{ROOT / "data/afd.sqlite"}?mode=ro'
        with sqlite3.connect(uri, uri=True) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM pages').fetchone()[0], 682)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT id FROM evidence').fetchone()[0], 'stendal-facebook-2025-06-04')
            self.assertEqual([x[0] for x in db.execute('SELECT page FROM pages ORDER BY page')], list(range(1, 683)))
            self.assertEqual(db.execute('SELECT source_url, sha256 FROM pages WHERE page=261').fetchone(),
                             (MANIFEST['pages'][260]['url'], MANIFEST['pages'][260]['sha256']))
            self.assertEqual(db.execute("SELECT value FROM metadata WHERE key='publication_policy'").fetchone()[0],
                             'reviewed_entries_only')

    def test_reviewed_entry_relations_and_draft_rejection(self):
        entry = {
            'id': 'test-entry', 'page_refs': [52, 53], 'people': ['Testperson'],
            'organizations': ['Testverein'], 'source_type': 'speech',
            'primary_source_url': None, 'quote': 'Testzitat',
            'claim_in_filing': 'Der Schriftsatz behauptet dies.', 'editorial_assessment': None,
            'verification_status': 'reviewed', 'reviewer': 'Test-Review', 'notes': '',
        }
        with sqlite3.connect(':memory:') as db:
            self.assertEqual(populate(db, MANIFEST, {'schema_version': 1, 'entries': [entry]}), 1)
            self.assertEqual(db.execute('SELECT page FROM evidence_pages ORDER BY page').fetchall(), [(52,), (53,)])
            self.assertEqual(db.execute('SELECT name FROM evidence_people').fetchone()[0], 'Testperson')
        entry['verification_status'] = 'draft'
        with sqlite3.connect(':memory:') as db:
            with self.assertRaisesRegex(ValueError, 'Unreviewed entry'):
                populate(db, MANIFEST, {'schema_version': 1, 'entries': [entry]})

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

import json
from pathlib import Path
import sqlite3
import unittest

from scripts.build_database import populate
from scripts.extract_candidates import candidates_for_page

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / 'data/pages.json').read_text(encoding='utf-8'))


class DatabaseTests(unittest.TestCase):
    def test_committed_database_separates_unverified_ocr_from_reviewed_evidence(self):
        uri = f'file:{ROOT / "data/afd.sqlite"}?mode=ro'
        with sqlite3.connect(uri, uri=True) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM pages').fetchone()[0], 682)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 14)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ocr_candidates WHERE status='ocr_unverified'").fetchone()[0], 50)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM page_progress').fetchone()[0], 682)
            self.assertEqual(db.execute('SELECT SUM(ocr_anchor_count) FROM page_progress').fetchone()[0], 1117)
            self.assertEqual(db.execute('SELECT SUM(indexed_ocr_count) FROM page_progress').fetchone()[0], 50)
            self.assertEqual(db.execute('SELECT SUM(image_checked_count) FROM page_progress').fetchone()[0], 14)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM page_progress WHERE full_review_status='complete'").fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM sources').fetchone()[0], 14)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM filing_citations').fetchone()[0], 14)
            self.assertEqual(db.execute('SELECT COUNT(DISTINCT page) FROM evidence_pages').fetchone()[0], 14)
            self.assertEqual(db.execute("SELECT id FROM evidence WHERE id='stendal-facebook-2025-06-04'").fetchone()[0], 'stendal-facebook-2025-06-04')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual([x[0] for x in db.execute('SELECT page FROM pages ORDER BY page')], list(range(1, 683)))
            self.assertEqual(db.execute('SELECT source_url, sha256 FROM pages WHERE page=261').fetchone(),
                             (MANIFEST['pages'][260]['url'], MANIFEST['pages'][260]['sha256']))
            self.assertEqual(db.execute("SELECT value FROM metadata WHERE key='publication_policy'").fetchone()[0],
                             'reviewed_evidence_and_labeled_ocr_anchors')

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
            self.assertEqual(populate(db, MANIFEST, {'schema_version': 2, 'entries': [entry]}), 1)
            self.assertEqual(db.execute('SELECT page FROM evidence_pages ORDER BY page').fetchall(), [(52,), (53,)])
            self.assertEqual(db.execute('SELECT name FROM actors').fetchone()[0], 'Testperson')
            self.assertEqual(db.execute('SELECT platform FROM sources').fetchone()[0], 'YouTube')
            self.assertEqual(db.execute('SELECT beleg_number FROM filing_citations').fetchone()[0], '7')
        entry['verification_status'] = 'draft'
        with sqlite3.connect(':memory:') as db:
            with self.assertRaisesRegex(ValueError, 'Unreviewed entry'):
                populate(db, MANIFEST, {'schema_version': 2, 'entries': [entry]})

    def test_candidate_rejection_and_full_page_review_are_explicit(self):
        evidence = json.loads((ROOT / 'data/evidence.json').read_text())
        candidates = json.loads((ROOT / 'data/ocr_candidates.json').read_text())
        inventory = json.loads((ROOT / 'data/ocr_inventory.json').read_text())
        first = candidates['entries'][0]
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

    def test_facets_and_date_semantics(self):
        uri = f'file:{ROOT / "data/afd.sqlite"}?mode=ro'
        with sqlite3.connect(uri, uri=True) as db:
            self.assertEqual(db.execute("""SELECT COUNT(*) FROM evidence e WHERE EXISTS (
                SELECT 1 FROM evidence_actors ea WHERE ea.evidence_id=e.id AND ea.actor_id='alice-weidel')""").fetchone()[0], 1)
            self.assertEqual(db.execute("""SELECT COUNT(*) FROM evidence e WHERE EXISTS (
                SELECT 1 FROM evidence_actors ea WHERE ea.evidence_id=e.id AND ea.actor_id='afd-kv-stendal')""").fetchone()[0], 1)
            self.assertEqual(db.execute("""SELECT COUNT(*) FROM evidence e WHERE EXISTS (
                SELECT 1 FROM evidence_sources es JOIN sources s ON s.id=es.source_id
                WHERE es.evidence_id=e.id AND s.platform='Facebook' AND s.type='social-post'
                AND s.published_on >= '2024-01-01')""").fetchone()[0], 4)
            self.assertEqual(db.execute("""SELECT COUNT(*) FROM evidence e WHERE EXISTS (
                SELECT 1 FROM evidence_sources es JOIN sources s ON s.id=es.source_id
                WHERE es.evidence_id=e.id AND s.published_on >= '2024-01-01')""").fetchone()[0], 13)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence WHERE occurred_start IS NULL').fetchone()[0], 4)

    def test_timeline_distribution_for_both_date_meanings(self):
        uri = f'file:{ROOT / "data/afd.sqlite"}?mode=ro'
        with sqlite3.connect(uri, uri=True) as db:
            source_year = """substr((SELECT MIN(s.published_on) FROM evidence_sources es
                JOIN sources s ON s.id=es.source_id WHERE es.evidence_id=e.id), 1, 4)"""
            source_rows = db.execute(f'SELECT {source_year} AS year, COUNT(*) FROM evidence e GROUP BY year').fetchall()
            event_rows = db.execute("""SELECT substr(e.occurred_start, 1, 4) AS year, COUNT(*)
                FROM evidence e GROUP BY year""").fetchall()
            self.assertEqual(dict(source_rows), {'2023': 1, '2025': 6, '2026': 7})
            self.assertEqual(dict(event_rows), {None: 4, '2025': 4, '2026': 6})
            self.assertEqual(sum(count for _, count in source_rows), 14)
            self.assertEqual(sum(count for _, count in event_rows), 14)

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

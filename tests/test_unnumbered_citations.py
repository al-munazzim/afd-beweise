import copy
import json
from pathlib import Path
from contextlib import closing
import sqlite3
import unittest

from scripts.build_database import populate

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / 'data/pages.json').read_text())
BASE = json.loads((ROOT / 'data/evidence.json').read_text())['entries'][0]


def sample():
    row = copy.deepcopy(BASE)
    row['filing_citations'] = []
    row['unnumbered_citations'] = [{'viewer_page': row['page_refs'][0],
                                    'reference_kind': 'parliamentary_document',
                                    'reference_text': 'Landtag, Drucksache 1/2, S. 1'}]
    return row


class UnnumberedCitationTests(unittest.TestCase):
    def build(self, row):
        with closing(sqlite3.connect(':memory:')) as db:
            populate(db, MANIFEST, {'schema_version': 2, 'entries': [row]})
            return (db.execute('SELECT viewer_page,reference_kind,reference_text FROM unnumbered_citations').fetchall(),
                    db.execute('SELECT COUNT(*) FROM filing_citations').fetchone()[0])

    def test_separate_lane_keeps_numbered_table_empty(self):
        row = sample()
        self.assertEqual(self.build(row), ([(row['page_refs'][0], 'parliamentary_document', 'Landtag, Drucksache 1/2, S. 1')], 0))

    def test_empty_and_false_numbered_citations_are_rejected(self):
        for variant in ('empty', 'false-number'):
            with self.subTest(variant=variant):
                row = sample()
                if variant == 'empty':
                    row['unnumbered_citations'] = []
                else:
                    row['filing_citations'] = [{'collection': 'Drucksache', 'collection_date': None,
                                                'beleg_number': '19/449', 'viewer_page': row['page_refs'][0]}]
                with self.assertRaises(ValueError):
                    self.build(row)

    def test_bad_reference_and_page_are_rejected(self):
        for field, value in [('reference_kind', 'beleg'), ('reference_text', ' '), ('viewer_page', 682)]:
            row = sample()
            row['unnumbered_citations'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.build(row)

    def test_ui_search_and_label(self):
        site = (ROOT / 'site.js').read_text()
        self.assertIn('FROM unnumbered_citations uc WHERE uc.evidence_id=e.id', site)
        self.assertIn('Quellenverweis ohne Belegnummer', site)
        self.assertIn('...(citations.length ? {belegnummer:', site)

    def test_release_maps_only_four_unnumbered_entries(self):
        release = json.loads((ROOT / 'data/unnumbered_page_findings_release.json').read_text())
        entries = {e['id']: e for e in json.loads((ROOT / 'data/evidence.json').read_text())['entries']}
        self.assertEqual(len(release['entries']), 4)
        self.assertEqual(len(release['holds']), 1)
        self.assertEqual(release['holds'][0]['viewer_page'], 428)
        for row in release['entries']:
            self.assertEqual(set(row), {'entry_id', 'viewer_page', 'reference_kind'})
            entry = entries[row['entry_id']]
            self.assertEqual(entry['filing_citations'], [])
            self.assertEqual(entry['sources'][0]['verification'], 'filing_only')
            self.assertEqual(entry['unnumbered_citations'][0]['viewer_page'], row['viewer_page'])
            self.assertEqual(entry['unnumbered_citations'][0]['reference_kind'], row['reference_kind'])

    def test_reference_text_search_finds_document_without_numbered_exhibit(self):
        with closing(sqlite3.connect(ROOT / 'data/afd.sqlite')) as db:
            hits = db.execute('''SELECT e.id FROM evidence e WHERE EXISTS (
                SELECT 1 FROM unnumbered_citations uc WHERE uc.evidence_id=e.id
                AND instr(lower(uc.reference_text), ?) > 0)''', ('drucksache 8/5479',)).fetchall()
            self.assertEqual(hits, [('filing-p555-unnumbered-deutschdenken',)])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM filing_citations WHERE evidence_id=?",
                                        hits[0]).fetchone()[0], 0)

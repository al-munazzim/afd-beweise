import json
from pathlib import Path
import sqlite3
import unittest

ROOT = Path(__file__).resolve().parents[1]

def load(name):
    return json.loads((ROOT / name).read_text())

class ParliamentaryWave2Tests(unittest.TestCase):
    def test_nine_separate_quotes_with_unprinted_references(self):
        rows = load('data/unnumbered_parliamentary_wave2.json')['entries']
        entries = load('data/evidence.json')['entries']
        self.assertEqual(len(entries), 1042)
        self.assertEqual(len(rows), 9)
        self.assertEqual([x['entry_id'] for x in rows], [x['id'] for x in entries[771:780]])
        self.assertEqual(len({x['quote'] for x in entries[771:780]}), 9)
        for row, entry in zip(rows, entries[771:780]):
            self.assertEqual(entry['filing_citations'], [])
            self.assertEqual(entry['sources'][0]['verification'], 'filing_only')
            self.assertEqual(entry['unnumbered_citations'][0]['reference_kind'], 'parliamentary_record')
            self.assertEqual(entry['unnumbered_citations'][0]['viewer_page'], row['citation_page'])
            self.assertIn(row['citation_page'], entry['page_refs'])
        self.assertEqual(entries[776]['page_refs'], [351, 352])
        self.assertEqual(entries[776]['unnumbered_citations'][0]['viewer_page'], 352)

    def test_interjections_not_silbersack_speech(self):
        entries = load('data/evidence.json')['entries'][778:780]
        self.assertEqual([e['quote'] for e in entries], ['Die haben wir doch schon!', 'Haben wir doch schon nicht mehr!'])
        self.assertEqual([e['actors'][0]['name'] for e in entries], ['Nadine Koppehel'] * 2)
        self.assertEqual([e['actors'][0]['role'] for e in entries], ['speaker'] * 2)
        self.assertEqual(entries[0]['sources'][0]['id'], entries[1]['sources'][0]['id'])
        self.assertNotIn('Silbersack', ' '.join(e['quote'] for e in entries))

    def test_database_count_and_reference_placement(self):
        with sqlite3.connect(ROOT / 'data/afd.sqlite') as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 1042)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM unnumbered_citations').fetchone()[0], 131)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM ocr_candidates').fetchone()[0], 1045)
            self.assertEqual(db.execute("SELECT viewer_page FROM unnumbered_citations WHERE evidence_id='filing-p351-unnumbered-beckamp-20-183'").fetchone(), (352,))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM filing_citations WHERE evidence_id LIKE 'filing-p587-unnumbered-%'").fetchone()[0], 0)

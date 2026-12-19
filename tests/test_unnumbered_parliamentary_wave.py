import json
from pathlib import Path
import sqlite3
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ParliamentaryWaveTests(unittest.TestCase):
    def test_exact_quote_free_release_and_citation_pages(self):
        wave = json.loads((ROOT / 'data/unnumbered_parliamentary_wave.json').read_text())
        entries = {e['id']: e for e in json.loads((ROOT / 'data/evidence.json').read_text())['entries']}
        self.assertEqual(len(wave['entries']), 13)
        self.assertEqual(len({r['entry_id'] for r in wave['entries']}), 13)
        self.assertEqual(wave['holds'], [])
        self.assertEqual([r['viewer_page'] for r in wave['entries']],
                         [591] * 3 + [190] * 2 + [118] + [355] * 4 + [380] * 2 + [573])
        self.assertNotIn('"quote"', json.dumps(wave))
        with sqlite3.connect(ROOT / 'data/afd.sqlite') as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 1019)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM unnumbered_citations').fetchone()[0], 122)
            for row in wave['entries']:
                e = entries[row['entry_id']]
                self.assertEqual(set(row), {'entry_id', 'viewer_page', 'citation_page', 'reference_kind'})
                self.assertEqual(e['filing_citations'], [])
                self.assertEqual(e['unnumbered_citations'][0]['viewer_page'], row['citation_page'])
                self.assertEqual(e['unnumbered_citations'][0]['reference_kind'], 'parliamentary_record')
                self.assertIn(row['citation_page'], e['page_refs'])
                self.assertEqual(e['sources'][0]['verification'], 'filing_only')
                self.assertEqual(db.execute('SELECT COUNT(*) FROM filing_citations WHERE evidence_id=?',
                                            (e['id'],)).fetchone()[0], 0)
                self.assertEqual(db.execute('SELECT reference_text FROM unnumbered_citations WHERE evidence_id=?',
                                            (e['id'],)).fetchone()[0], e['unnumbered_citations'][0]['reference_text'])
            self.assertEqual(entries['filing-p355-unnumbered-curio-21-18']['page_refs'], [355, 356])
            self.assertNotEqual(entries['filing-p591-unnumbered-mang-16211']['sources'][0]['id'],
                                entries['filing-p591-unnumbered-mang-16242']['sources'][0]['id'])


if __name__ == '__main__':
    unittest.main()

import json
from pathlib import Path
import unittest

from scripts.index_ocr_candidates import citation_excerpt, inventory_from_candidates, select

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / 'data/pages.json').read_text())


class CandidateWorkflowTests(unittest.TestCase):
    def test_selects_distinct_pages_and_never_repeats_indexed_ids(self):
        rows = [
            {'id': f'page-{page:03}-ref-{number}-01', 'viewer_page': page,
             'cited_beleg_number': str(number), 'image_sha256': MANIFEST['pages'][page - 1]['sha256'],
             'ocr_context': f'Materialsammlung 21.05.2026 Beleg Nr. {number}: Quelle vom 01.01.2026, abgerufen am 02.01.2026'}
            for page, number in [(100, 1), (100, 2), (101, 3), (102, 4), (103, 5)]
        ]
        inventory = inventory_from_candidates(MANIFEST, rows)
        public = {'entries': []}
        empty = {'entries': []}
        first, selected = select(rows, public, empty, inventory, 2, 'run-one')
        self.assertEqual([x['viewer_page'] for x in selected], [100, 101])
        self.assertEqual(len({x['id'] for x in selected}), 2)
        second, next_two = select(rows, public, first, inventory, 2, 'run-two')
        self.assertEqual([x['viewer_page'] for x in next_two], [102, 103])
        self.assertEqual(len({x['id'] for x in second['entries']}), 4)
        third, revisited = select(rows, public, second, inventory, 1, 'run-three')
        self.assertEqual(revisited[0]['viewer_page'], 100)
        self.assertNotEqual(revisited[0]['id'], selected[0]['id'])
        self.assertEqual(len(third['entries']), 5)

    def test_ocr_excerpt_is_not_a_verified_quote(self):
        row = {'cited_beleg_number': '42', 'ocr_context': '„ein ungesichertes Zitat“\n\nBeleg Nr. 42: OCR-Quelle vom 01.01.2026, abgerufen am 02.01.2026'}
        excerpt = citation_excerpt(row)
        assert excerpt is not None
        self.assertTrue(excerpt.startswith('Beleg Nr. 42:'))
        self.assertNotIn('ungesichertes Zitat', excerpt)


if __name__ == '__main__':
    unittest.main()

"""Synthetic offline fixture: planning never implies that an image was viewed."""
import hashlib
import tempfile
import unittest
from pathlib import Path

from scripts.extract_candidates import candidates_for_page
from scripts.plan_full_coverage import plan


class FullCoveragePlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.images, self.ocr, self.reviews = (root / name for name in ('images', 'ocr', 'reviews'))
        for path in (self.images, self.ocr, self.reviews):
            path.mkdir()
        self.pages = []
        self.rows = []
        self.inventory = []
        for number, text in [(1, 'Beleg Nr. 7 and Beleg Nr. 7'), (2, 'No OCR anchor')]:
            image = b'fixture' + bytes([number])
            digest = hashlib.sha256(image).hexdigest()
            (self.images / f'page-{number:03}.webp').write_bytes(image)
            (self.ocr / f'page-{number:03}.txt').write_text(text)
            page = {'page': number, 'url': 'https://example.invalid/page', 'sha256': digest}
            self.pages.append(page)
            rows = list(candidates_for_page(number, text, page))
            self.rows.extend(rows)
            self.inventory.append({'page': number, 'image_sha256': digest,
                                   'ocr_anchor_count': len(rows)})

    def build(self, rows=None, inventory=None):
        return plan({'pages': self.pages}, {'pages': inventory if inventory is not None else self.inventory},
                    rows if rows is not None else self.rows, {'entries': []}, {'completed_pages': []},
                    {'entries': [{'filing_citations': [{'viewer_page': 1, 'beleg_number': '7'}]}]},
                    self.reviews, self.images, self.ocr)

    def test_all_occurrences_and_zero_page_remain_pending(self):
        result = self.build()
        self.assertEqual(result['coverage'], {'pages': 2, 'anchors': 2,
                                               'zero_ocr_pages': 1, 'completed_pages': 0})
        self.assertEqual([x['id'] for x in result['pages'][0]['anchors']],
                         [r['id'] for r in self.rows])
        self.assertTrue(all(x['duplicate_link_review'] for x in result['pages'][0]['anchors']))
        self.assertTrue(result['pages'][1]['visual_scan_required'])
        self.assertEqual(result, self.build())

    def test_duplicate_changed_inventory_missing_image_and_ocr_refused(self):
        with self.assertRaisesRegex(ValueError, 'duplicate candidate'):
            self.build(rows=self.rows + [self.rows[0]])
        changed = [dict(x) for x in self.inventory]
        changed[0]['ocr_anchor_count'] = 1
        with self.assertRaisesRegex(ValueError, 'inventory mismatch'):
            self.build(inventory=changed)
        (self.images / 'page-001.webp').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'image page 1'):
            self.build()
        (self.images / 'page-001.webp').write_bytes(b'fixture\x01')
        (self.ocr / 'page-001.txt').write_text('Beleg Nr. 7')
        with self.assertRaisesRegex(ValueError, 'OCR text/candidate mismatch'):
            self.build()


if __name__ == '__main__':
    unittest.main()

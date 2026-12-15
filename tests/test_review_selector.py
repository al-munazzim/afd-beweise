import hashlib
from pathlib import Path
import tempfile
import unittest

from scripts.select_review_worklist import select


class ReviewSelectorTests(unittest.TestCase):
    def test_selects_distinct_unreviewed_ids_and_validates_actual_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            images = root/'images'
            ocr = root/'ocr'
            images.mkdir()
            ocr.mkdir()
            rows, pages, inventory = [], [], []
            for page in range(1, 5):
                content = f'image {page}'.encode()
                digest = hashlib.sha256(content).hexdigest()
                (images/f'page-{page:03}.webp').write_bytes(content)
                (ocr/f'page-{page:03}.txt').write_text(f'Beleg Nr. {page}')
                pages.append({'page': page, 'sha256': digest})
                inventory.append({'page': page, 'image_sha256': digest})
                rows.append({'id': f'page-{page:03}-ref-{page}-01', 'viewer_page': page,
                             'beleg_number': str(page), 'ocr_excerpt': f'Beleg Nr. {page}',
                             'image_sha256': digest, 'status': 'ocr_unverified' if page != 4 else 'image_reviewed'})
            result = select({'entries': rows}, {'pages': pages}, {'pages': inventory},
                            {rows[0]['id']}, 2, images, ocr)
            self.assertEqual([x['candidate_id'] for x in result], [rows[1]['id'], rows[2]['id']])
            with self.assertRaisesRegex(ValueError, 'Only 2 eligible'):
                select({'entries': rows}, {'pages': pages}, {'pages': inventory},
                       {rows[0]['id']}, 3, images, ocr)
            (images/'page-002.webp').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'mismatched local image'):
                select({'entries': rows}, {'pages': pages}, {'pages': inventory},
                       {rows[0]['id']}, 2, images, ocr)


if __name__ == '__main__':
    unittest.main()

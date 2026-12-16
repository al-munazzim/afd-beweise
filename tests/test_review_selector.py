import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import select_review_worklist as selector
from scripts.select_review_worklist import select


class ReviewSelectorTests(unittest.TestCase):
    def test_new_worklists_require_full_quote_boundary_protocol(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); data = root/'data'; reviews = root/'reviews'
            images = root/'images'; ocr = root/'ocr'
            for path in (data, reviews, images, ocr):
                path.mkdir()
            content = b'fixture image'
            digest = hashlib.sha256(content).hexdigest()
            (images/'page-001.webp').write_bytes(content)
            (ocr/'page-001.txt').write_text('Beleg Nr. 7')
            (data/'pages.json').write_text(json.dumps({'pages':[{'page':1,'sha256':digest}]}))
            (data/'ocr_inventory.json').write_text(json.dumps({'pages':[{'page':1,'image_sha256':digest}]}))
            (data/'ocr_candidates.json').write_text(json.dumps({'entries':[
                {'id':'page-001-ref-7-01','viewer_page':1,'beleg_number':'7',
                 'ocr_excerpt':'Beleg Nr. 7','image_sha256':digest,'status':'ocr_unverified'}]}))
            (data/'process_runs.json').write_text(json.dumps({'runs':[]}))
            args = ['select_review_worklist','--batch-id','ocr-batch-005-fixture',
                    '--count','1','--part-size','1','--reviews',str(reviews),
                    '--images',str(images),'--ocr',str(ocr)]
            with patch.object(selector, 'ROOT', root), patch.object(sys, 'argv', args):
                selector.main()
            for name in ('ocr-batch-005-fixture.worklist.json',
                         'ocr-batch-005-fixture.part-1.worklist.json'):
                saved = json.loads((reviews/name).read_text())
                self.assertEqual(saved['required_decision_schema_version'], 2)
                self.assertEqual([x['candidate_id'] for x in saved['entries']], ['page-001-ref-7-01'])
            master = reviews/'ocr-batch-005-fixture.worklist.json'
            original = master.read_bytes()
            with patch.object(selector, 'ROOT', root), patch.object(sys, 'argv', args):
                with self.assertRaises(SystemExit):
                    selector.main()
            self.assertEqual(master.read_bytes(), original)
            (reviews/'ocr-batch-006-partial.worklist.json').write_text('{}')
            partial_args = args.copy()
            partial_args[partial_args.index('ocr-batch-005-fixture')] = 'ocr-batch-006-partial'
            with patch.object(selector, 'ROOT', root), patch.object(sys, 'argv', partial_args):
                with self.assertRaises(SystemExit):
                    selector.main()
            self.assertFalse((reviews/'ocr-batch-006-partial.part-1.worklist.json').exists())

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

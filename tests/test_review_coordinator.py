import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from scripts.coordinate_review_batch import prepare, status


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.data = self.root / 'data'
        self.reviews = self.root / 'local/reviews'
        self.images = self.root / 'pages'
        self.ocr = self.root / 'ocr'
        for path in (self.data, self.reviews, self.images, self.ocr):
            path.mkdir(parents=True)
        self.digest = hashlib.sha256(b'fixture image').hexdigest()
        (self.images / 'page-001.webp').write_bytes(b'fixture image')
        (self.ocr / 'page-001.txt').write_text('Beleg Nr. 1')
        self.save('pages.json', {'pages': [{'page': 1, 'sha256': self.digest}]})
        self.save('ocr_inventory.json', {'pages': [{'page': 1, 'image_sha256': self.digest}]})
        self.save('process_runs.json', {'runs': []})
        self.rows = [{'id': f'anchor-{n:03}', 'viewer_page': 1, 'beleg_number': str(n),
                      'ocr_excerpt': 'unverified fixture', 'image_sha256': self.digest,
                      'status': 'ocr_unverified'} for n in range(120)]
        self.save('ocr_candidates.json', {'entries': self.rows})

    def save(self, name, value):
        (self.data / name).write_text(json.dumps(value))

    def run_prepare(self, batch='ocr-batch-test-100'):
        return prepare(self.root, self.reviews, self.images, self.ocr, batch)

    def test_prepare_resume_and_partial_qc(self):
        first = self.run_prepare()
        self.assertEqual((first['selected'], first['reviewed_parts']), (100, 0))
        target = self.reviews / 'ocr-batch-test-100.handoff'
        self.assertEqual(self.run_prepare(), first)
        ids = json.loads((target / 'state.json').read_text())['selected_ids']
        self.assertEqual(len(set(ids)), 100)
        with self.assertRaisesRegex(ValueError, 'Only 20 eligible'):
            self.run_prepare('ocr-batch-next-100')
        decisions = {'schema_version': 2, 'entries': [{'candidate_id': id} for id in ids[:10]]}
        (target / 'part-1.decisions.json').write_text(json.dumps(decisions))
        partial = status(target)
        self.assertEqual(partial['reviewed_parts'], 1)
        self.assertTrue(partial['parts'][0]['needs_independent_qc'])
        (target / 'part-1.qc.json').write_text(json.dumps({'batch_id': 'ocr-batch-test-100', 'part': 1,
                             'entries': [{'candidate_id': id, 'qc': 'hold'} for id in ids[:9]]}))
        self.assertTrue(status(target)['parts'][0]['needs_qc_check'])
        (self.reviews / 'ocr-batch-other-100.worklist.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'already in use'):
            self.run_prepare('ocr-batch-other-100')

    def test_old_worklists_excluded_and_shortage_is_non_destructive(self):
        (self.reviews / 'ocr-batch-old.worklist.json').write_text(json.dumps({'entries': [
            {'candidate_id': r['id']} for r in self.rows[:25]]}))
        with self.assertRaisesRegex(ValueError, 'Only 95 eligible'):
            self.run_prepare()
        self.assertFalse((self.reviews / 'ocr-batch-test-100.handoff').exists())

    def test_missing_image_duplicate_id_and_incomplete_reservation(self):
        (self.images / 'page-001.webp').unlink()
        with self.assertRaisesRegex(ValueError, 'missing/mismatched'):
            self.run_prepare()
        (self.images / 'page-001.webp').write_bytes(b'fixture image')
        self.rows[1]['id'] = self.rows[0]['id']
        self.save('ocr_candidates.json', {'entries': self.rows})
        with self.assertRaisesRegex(ValueError, 'duplicate public candidate id'):
            self.run_prepare()
        target = self.reviews / 'ocr-batch-test-100.handoff'
        target.mkdir()
        with self.assertRaises(FileNotFoundError):
            self.run_prepare()


if __name__ == '__main__':
    unittest.main()

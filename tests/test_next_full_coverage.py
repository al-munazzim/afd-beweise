"""Selection and interrupted-run regression; never asserts a page was viewed."""
import json
from pathlib import Path
import tempfile
import unittest

from scripts.next_full_coverage import select, write_batch


class NextFullCoverageTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'part.json'
        self.queue = {'schema_version': 1, 'run_id': 'fixture', 'pages': [
            {'page': 1, 'image_sha256': 'hash1', 'anchors': [{'id': 'a'}, {'id': 'b'}]},
            {'page': 2, 'image_sha256': 'hash2', 'anchors': []},
            {'page': 3, 'image_sha256': 'hash3', 'anchors': [{'id': 'c'}]}]}
        self.reviews = {'schema_version': 1, 'completed_pages': []}

    def write(self, batch, path=None):
        return write_batch(path or self.path, batch, self.queue)

    def test_bounded_resume_and_new_batch_only_after_verified_closure(self):
        first = select(self.queue, self.reviews, 2)
        self.assertEqual([p['page'] for p in first['pages']], [1, 2])
        self.assertEqual(first['pages'][0]['anchor_ids'], ['a', 'b'])
        self.assertEqual(first['pages'][1]['anchor_ids'], [])
        self.assertTrue(self.write(first)[1])
        self.assertEqual(json.loads(self.path.read_text()), first)
        self.assertFalse(self.write(first)[1])
        # A selection alone cannot skip a page on retry, even after a crash.
        self.assertEqual([p['page'] for p in select(self.queue, self.reviews, 2)['pages']], [1, 2])
        self.reviews['completed_pages'].append({
            'page': 1, 'image_sha256': 'hash1', 'reviewer': 'fixture',
            'reviewed_on': '2026-12-16', 'visual_scan_complete': True,
            'anchor_ids': ['a', 'b']})
        self.assertEqual([p['page'] for p in select(self.queue, self.reviews, 2)['pages']], [2, 3])
        old, created = self.write(select(self.queue, self.reviews, 2))
        self.assertFalse(created)
        self.assertEqual([p['page'] for p in old['pages']], [1, 2])
        new, created = self.write(select(self.queue, self.reviews, 2), self.path.parent/'part-2.json')
        self.assertTrue(created)
        self.assertEqual([p['page'] for p in new['pages']], [2, 3])

    def test_refuse_unverified_completion_and_overwrite(self):
        self.reviews['completed_pages'] = [{'page': 2, 'image_sha256': 'hash2',
                                             'reviewer': 'fixture', 'reviewed_on': '2026-12-16'}]
        with self.assertRaisesRegex(ValueError, 'closure fields'):
            select(self.queue, self.reviews, 1)
        self.reviews['completed_pages'] = []
        self.write(select(self.queue, self.reviews, 1))
        with self.assertRaisesRegex(ValueError, 'another queue/count'):
            self.write(select(self.queue, self.reviews, 2))
        self.queue['pages'][0]['anchors'][0]['id'] = 'changed'
        with self.assertRaisesRegex(ValueError, 'another queue/count'):
            self.write(select(self.queue, self.reviews, 1))

    def test_tampered_replay_fails_closed(self):
        first = select(self.queue, self.reviews, 2)
        self.write(first)
        for mutation in (lambda x: x['pages'][0].update(anchor_ids=['other']),
                         lambda x: x['pages'][1].update(image_sha256='wrong'),
                         lambda x: x['pages'].append(x['pages'][0]),
                         lambda x: x.update(queue_run_id='unrelated')):
            changed = json.loads(json.dumps(first))
            mutation(changed)
            self.path.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, 'invalid page selection|another queue'):
                self.write(first)

    def test_invalid_queue_or_duplicate_anchor_refused(self):
        self.queue['pages'][2]['anchors'][0]['id'] = 'a'
        with self.assertRaisesRegex(ValueError, 'duplicate anchor'):
            select(self.queue, self.reviews, 1)
        self.queue['pages'][2]['anchors'][0]['id'] = 'c'
        with self.assertRaisesRegex(ValueError, 'positive'):
            select(self.queue, self.reviews, 0)
        self.queue['pages'][2]['page'] = 4
        with self.assertRaisesRegex(ValueError, 'contiguous'):
            select(self.queue, self.reviews, 1)


if __name__ == '__main__':
    unittest.main()

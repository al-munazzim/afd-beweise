"""Hermetic availability checks: no real private leads or downloaded images."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts import report_review_availability as report


class AvailabilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'data').mkdir()
        (self.root / 'local/reviews').mkdir(parents=True)
        self.digests = {p: hashlib.sha256(f'image {p}'.encode()).hexdigest() for p in (1, 2, 3)}
        self.rows = [self.candidate('a', 1, '11'), self.candidate('b', 1, '12'),
                     self.candidate('c', 2, '13'), self.candidate('d', 3, '14')]
        self.put('local/candidates.jsonl', '\n'.join(json.dumps(r) for r in self.rows) + '\n')
        self.put('data/pages.json', {'pages': [{'page': p, 'sha256': h} for p, h in self.digests.items()]})
        self.put('data/ocr_inventory.json', {'pages': [{'page': p, 'image_sha256': h,
                 'ocr_anchor_count': sum(r['viewer_page'] == p for r in self.rows)} for p, h in self.digests.items()]})
        self.put('data/ocr_candidates.json', {'schema_version': 1, 'entries': [
            {'id': 'a', 'viewer_page': 1, 'beleg_number': '11', 'image_sha256': self.digests[1], 'status': 'ocr_unverified'}]})
        self.put('data/evidence.json', {'entries': [{'filing_citations': [{'viewer_page': 1, 'beleg_number': '12'}]}]})
        self.put('data/process_runs.json', {'runs': []})
        self.put('data/page_scans.json', {'schema_version': 1, 'scans': [
            {'page': 3, 'image_sha256': self.digests[3], 'status': 'image_sighted_for_anchor_discovery'}]})
        self.put('data/page_single_read_sightings.json', {'schema_version': 1, 'sightings': [
            {'page': 2, 'image_sha256': self.digests[2], 'status': 'image_sighted_single_read'}]})
        self.put('data/page_reviews.json', {'schema_version': 1, 'completed_pages': []})

    def candidate(self, ident, page, number):
        return {'id': ident, 'status': 'unreviewed_ocr_candidate', 'viewer_page': page, 'cited_beleg_number': number,
                'image_sha256': self.digests[page], 'ocr_context': f'Beleg Nr. {number} is cited here and has sufficient context.'}

    def put(self, name, value):
        path = self.root / name
        path.write_text(value if isinstance(value, str) else json.dumps(value))

    def closed_page(self, page=2):
        return {'page': page, 'image_sha256': self.digests[page],
                'reviewer': 'fixture', 'reviewed_on': '2026-12-16',
                'visual_scan_complete': True,
                'anchor_ids': [r['id'] for r in self.rows if r['viewer_page'] == page]}

    def test_completed_page_requires_verified_closure_fields(self):
        valid = self.closed_page()
        self.put('data/page_reviews.json', {'schema_version': 1, 'completed_pages': [valid]})
        self.assertEqual(report.availability(self.root)['pages']['fully_completed'], 1)
        variants = [
            {'image_sha256': 'wrong'}, {'reviewer': '  '}, {'reviewed_on': '2026-02-30'},
            {'reviewed_on': ''}, {'visual_scan_complete': False},
            {'anchor_ids': []}, {'anchor_ids': ['c', 'c']},
            {'anchor_ids': ['c', 'unknown']},
        ]
        for change in variants:
            with self.subTest(change=change):
                self.put('data/page_reviews.json', {'schema_version': 1,
                         'completed_pages': [{**valid, **change}]})
                with self.assertRaises(ValueError):
                    report.availability(self.root)

    def test_completed_page_cannot_leave_pending_ocr(self):
        self.put('data/page_reviews.json', {'schema_version': 1,
                 'completed_pages': [self.closed_page(1)]})
        with self.assertRaisesRegex(ValueError, 'open OCR'):
            report.availability(self.root)

    def test_zero_ocr_page_closes_only_with_empty_anchor_ids(self):
        self.rows = self.rows[:-1]
        self.put('local/candidates.jsonl', '\n'.join(json.dumps(r) for r in self.rows))
        inventory = json.loads((self.root / 'data/ocr_inventory.json').read_text())
        inventory['pages'][2]['ocr_anchor_count'] = 0
        self.put('data/ocr_inventory.json', inventory)
        self.put('data/page_reviews.json', {'schema_version': 1,
                 'completed_pages': [self.closed_page(3)]})
        self.assertEqual(report.availability(self.root)['pages']['zero_ocr_fully_completed'], 1)

    def test_count_is_not_accepted_as_abbreviation_for_counts(self):
        result = subprocess.run([sys.executable, str(Path(report.__file__)),
                                 '--root', str(self.root), '--count', '2'],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('unrecognized arguments: --count', result.stderr)

    def test_exact_id_exclusion_not_page_exclusion_and_separate_units(self):
        self.put('local/reviews/ocr-batch-xyz.worklist.json', {'entries': [{'candidate_id': 'c'}]})
        result = report.availability(self.root, (1, 10))
        self.assertEqual(result['ocr']['fresh_ids'], ['d'])
        self.assertEqual(result['ocr']['raw_ids'], 4)
        self.assertEqual(result['ocr']['indexed'], 1)
        self.assertEqual(result['ocr']['local_exclusions_raw_unindexed'], 1)
        self.assertEqual(result['ocr']['published_pair_exclusions_raw_unindexed'], 1)
        self.assertEqual(result['ocr']['deficits'], {'1': 0, '10': 9})
        self.assertEqual(result['pages']['image_sighted'], 2)
        self.assertEqual(result['pages']['independently_qc_audited'], 1)
        self.assertEqual(result['pages']['single_read'], 1)
        self.assertEqual(result['pages']['unsighted'], 1)
        self.assertEqual(result['pages']['zero_ocr'], 0)
        self.assertEqual(result['pages']['fully_completed'], 0)
        self.assertEqual(result['pages']['sighted_with_ocr'], 2)

    def test_sighting_lanes_must_not_overlap(self):
        self.put('data/page_single_read_sightings.json', {'schema_version': 1, 'sightings': [
            {'page': 3, 'image_sha256': self.digests[3], 'status': 'image_sighted_single_read'}]})
        with self.assertRaisesRegex(ValueError, 'overlapping'):
            report.availability(self.root)

    def test_indexed_or_reserved_id_does_not_exclude_other_id_on_same_page(self):
        self.put('data/evidence.json', {'entries': []})
        self.put('local/reviews/ocr-batch-x.worklist.json', {'entries': [{'candidate_id': 'c'}]})
        result = report.availability(self.root, (10,))
        self.assertEqual(result['ocr']['fresh_ids'], ['d', 'b'])

    def test_reservations_and_process_runs_exclude_exact_ids(self):
        self.put('local/reviews/ocr-batch-xyz.worklist.json', {'entries': [{'candidate_id': 'c'}]})
        self.put('data/process_runs.json', {'runs': [{'decisions': [{'candidate_id': 'd'}]}]})
        self.assertEqual(report.availability(self.root, (10,))['ocr']['fresh_ids'], [])

    def test_duplicate_raw_and_indexed_ids_fail_closed(self):
        self.put('local/candidates.jsonl', '\n'.join(json.dumps(r) for r in self.rows + [self.rows[0]]))
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            report.availability(self.root, (10,))
        self.put('local/candidates.jsonl', '\n'.join(json.dumps(r) for r in self.rows))
        ledger = json.loads((self.root / 'data/ocr_candidates.json').read_text())
        ledger['entries'].append(ledger['entries'][0])
        self.put('data/ocr_candidates.json', ledger)
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            report.availability(self.root, (10,))

    def test_missing_private_input_and_hash_mismatch_fail_closed(self):
        (self.root / 'local/candidates.jsonl').unlink()
        with self.assertRaises((ValueError, FileNotFoundError)):
            report.availability(self.root, (10,))
        self.put('local/candidates.jsonl', '\n'.join(json.dumps(r) for r in self.rows))
        self.rows[1]['image_sha256'] = 'bad'
        self.put('local/candidates.jsonl', '\n'.join(json.dumps(r) for r in self.rows))
        with self.assertRaisesRegex(ValueError, 'image|manifest'):
            report.availability(self.root, (10,))

    def test_corrupt_or_absent_private_reviews_fail_closed(self):
        self.put('local/reviews/ocr-batch-x.worklist.json', '{broken')
        with self.assertRaises(json.JSONDecodeError):
            report.availability(self.root, (10,))
        (self.root / 'local/reviews/ocr-batch-x.worklist.json').unlink()
        (self.root / 'local/reviews').rmdir()
        with self.assertRaisesRegex(ValueError, 'Local reviews directory'):
            report.availability(self.root, (10,))

    def test_empty_valid_inventory_reports_no_fresh_ids(self):
        self.put('local/candidates.jsonl', '')
        self.put('data/ocr_candidates.json', {'schema_version': 1, 'entries': []})
        self.put('data/ocr_inventory.json', {'pages': [
            {'page': p, 'image_sha256': h, 'ocr_anchor_count': 0} for p, h in self.digests.items()]})
        self.assertEqual(report.availability(self.root, (10,))['ocr']['fresh_ids'], [])

    def test_bad_raw_status_fails_closed(self):
        self.rows[0]['status'] = 'mystery'
        self.put('local/candidates.jsonl', '\n'.join(json.dumps(r) for r in self.rows))
        with self.assertRaisesRegex(ValueError, 'raw candidate status'):
            report.availability(self.root, (10,))

    def test_bad_status_partition_and_zero_ocr_overlap(self):
        inventory = json.loads((self.root / 'data/ocr_inventory.json').read_text())
        inventory['pages'][2]['ocr_anchor_count'] = 0
        self.put('data/ocr_inventory.json', inventory)
        with self.assertRaisesRegex(ValueError, 'inventory'):
            report.availability(self.root, (10,))
        self.rows = self.rows[:-1]
        self.put('local/candidates.jsonl', '\n'.join(json.dumps(r) for r in self.rows))
        result = report.availability(self.root, (10,))
        self.assertEqual(result['pages']['zero_ocr'], 1)
        self.assertEqual(result['pages']['sighted_zero_ocr'], 1)
        ledger = json.loads((self.root / 'data/ocr_candidates.json').read_text())
        ledger['entries'][0]['status'] = 'mystery'
        self.put('data/ocr_candidates.json', ledger)
        with self.assertRaisesRegex(ValueError, 'status'):
            report.availability(self.root, (10,))


if __name__ == '__main__':
    unittest.main()

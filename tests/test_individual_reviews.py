import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from jsonschema import Draft202012Validator

from scripts.audit_individual_reviews import audit

ROOT = Path(__file__).resolve().parents[1]


class IndividualReviewAuditTests(unittest.TestCase):
    def test_ten_sequential_decisions_are_checked_against_public_ledger_and_images(self):
        schema = json.loads((ROOT/'data/evidence.schema.json').read_text())
        validator = Draft202012Validator({'$schema': schema['$schema'], '$defs': schema['$defs'], '$ref': '#/$defs/entry'})
        with tempfile.TemporaryDirectory() as temp:
            images = Path(temp)
            entries = []
            pages = []
            public = {'entries': []}
            for page in range(1, 11):
                content = f'image {page}'.encode()
                path = images/f'page-{page:03}.webp'
                path.write_bytes(content)
                digest = hashlib.sha256(content).hexdigest()
                item = {'candidate_id': f'page-{page:03}-ref-{page}-01', 'viewer_page': page,
                        'beleg_number': str(page), 'image_sha256': digest}
                entries.append(item)
                pages.append({'page': page, 'sha256': digest})
                public['entries'].append({'id': item['candidate_id'], 'status': 'ocr_unverified'})
            worklist = {'entries': entries}
            manifest = {'pages': pages}
            records = [dict(candidate_id=x['candidate_id'], viewer_page=x['viewer_page'],
                            beleg_number=x['beleg_number'], image_sha256=x['image_sha256'],
                            started_at_utc='2026-12-15T13:00:00Z', ended_at_utc='2026-12-15T13:00:02Z',
                            elapsed_seconds=2, decision='unclear', reason='Nicht eindeutig im Test',
                            image_quote_verified=False, image_citation_verified=False, entry=None)
                       for x in entries]
            report = audit(worklist, {'entries': records}, public, manifest, validator, images, images)
            self.assertEqual(report['global_problems'], [])
            self.assertTrue(all(not r['problems'] for r in report['decisions']))
            self.assertEqual(report['total_elapsed_seconds'], 20)
            wrong_size = audit(worklist, {'entries': records}, public, manifest, validator, images, images, expected_count=30)
            self.assertIn('expected_exactly_30', wrong_size['global_problems'])
            records[0]['decision'] = 'evidence_ready'
            bad = audit(worklist, {'entries': records}, public, manifest, validator, images, images)
            self.assertIn('invalid_evidence_schema', bad['decisions'][0]['problems'])
            records[0]['decision'] = 'unclear'
            records[0]['image_sha256'] = '0'*64
            bad = audit(worklist, {'entries': records}, public, manifest, validator, images, images)
            self.assertIn('image_hash_mismatch', bad['decisions'][0]['problems'])


if __name__ == '__main__':
    unittest.main()

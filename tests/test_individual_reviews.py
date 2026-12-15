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
    def test_v2_cross_page_quote_requires_verified_full_boundaries(self):
        import copy
        schema = json.loads((ROOT/'data/evidence.schema.json').read_text())
        validator = Draft202012Validator({'$schema': schema['$schema'], '$defs': schema['$defs'], '$ref': '#/$defs/entry'})
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            images = root/'images'; ocr = root/'ocr'; images.mkdir(); ocr.mkdir()
            pages = []
            for page in (1, 2):
                content = f'image {page}'.encode()
                (images/f'page-{page:03}.webp').write_bytes(content)
                pages.append({'page': page, 'sha256': hashlib.sha256(content).hexdigest()})
            (ocr/'page-002.txt').write_text('Beleg Nr. 108: Belegzeile')
            item = {'candidate_id':'page-002-ref-108-01','viewer_page':2,'beleg_number':'108','image_sha256':pages[1]['sha256']}
            entry = copy.deepcopy(next(x for x in json.loads((ROOT/'data/evidence.json').read_text())['entries']
                                       if x['id']=='patrick-heinz-westpol-2026-01-18'))
            entry['quote']='Alter Wein in neuen Schläuchen. Wir können darüberstehen.'
            entry['page_refs']=[1,2]
            entry['filing_citations'][0]['viewer_page']=2
            record: dict[str, object] = dict(candidate_id=item['candidate_id'],viewer_page=2,beleg_number='108',
                          image_sha256=item['image_sha256'],started_at_utc='2026-12-15T13:00:00Z',
                          ended_at_utc='2026-12-15T13:00:02Z',elapsed_seconds=2,decision='evidence_ready',
                          reason='Bildgeprüfter Test',observed_citation='Beleg 108',image_quote_verified=True,
                          image_citation_verified=True,entry=entry)
            public = {'entries':[{'id':item['candidate_id'],'status':'ocr_unverified'}]}
            args = ({'entries':[item], 'required_decision_schema_version':2}, {'schema_version':2,'entries':[record]}, public,
                    {'pages':pages},validator,images,ocr)
            self.assertIn('decision_schema_version_mismatch', audit(
                {'entries':[item], 'required_decision_schema_version':2},
                {'schema_version':1,'entries':[record]}, public, {'pages':pages},
                validator,images,ocr,expected_count=1)['global_problems'])
            errors = audit(*args,expected_count=1)['decisions'][0]['problems']
            self.assertIn('missing_full_quote_boundary_check',errors)
            record.update(full_filing_quote_verified=True,quote_start_page=1,quote_end_page=2,
                          quote_pages_checked=[1,2],observed_quote_start='Alter Wein',
                          observed_quote_end='darüberstehen.')
            errors = audit(*args,expected_count=1)['decisions'][0]['problems']
            self.assertEqual(errors,[])
            record['quote_pages_checked']=[2]
            errors = audit(*args,expected_count=1)['decisions'][0]['problems']
            self.assertIn('quote_pages_incomplete',errors)
            record['quote_pages_checked']=[1,2]
            record['observed_quote_start']='Falscher Anfang'
            errors = audit(*args,expected_count=1)['decisions'][0]['problems']
            self.assertIn('quote_boundary_mismatch',errors)
            record['observed_quote_start']='Alter Wein'
            record['quote_start_page']=2
            record['quote_pages_checked']=[2]
            entry['page_refs']=[2]
            errors = audit(*args,expected_count=1)['decisions'][0]['problems']
            self.assertIn('prior_page_check_required',errors)
            record['neighbor_pages_checked']=[1]
            errors = audit(*args,expected_count=1)['decisions'][0]['problems']
            self.assertNotIn('prior_page_check_required',errors)


if __name__ == '__main__':
    unittest.main()

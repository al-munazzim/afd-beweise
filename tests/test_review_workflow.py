import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from jsonschema import Draft202012Validator
from scripts.audit_review_batches import audit_batch
from scripts.merge_reviewed_batches import merge
from scripts.prepare_review_batches import prepare

ROOT = Path(__file__).resolve().parents[1]


class ReviewWorkflowTests(unittest.TestCase):
    def test_batch_selection_is_disjoint_and_skips_published_pages(self):
        context = '„Zitat“ Materialsammlung 21.05.2026 Beleg Nr. 5: Tweet vom 01.01.2026, abgerufen 02.01.2026'
        candidates = [{'id': f'page-{n:03}-ref-5-01', 'viewer_page': n, 'cited_beleg_number': '5',
                       'ocr_context': context, 'image_sha256': 'x', 'image_url': 'https://example.test/'}
                      for n in range(50, 70)]
        batches = prepare(candidates, {'entries': [{'page_refs': [50]}]}, batch_count=2, options_per_batch=4)
        pages = [r['viewer_page'] for batch in batches for r in batch]
        self.assertEqual(len(pages), 8)
        self.assertEqual(len(set(pages)), 8)
        self.assertNotIn(50, pages)
        self.assertEqual(prepare(candidates, {'entries': [{'page_refs': [50]}]}, 2, 4), batches)

    def test_merge_two_citations_of_same_quote_without_double_counting_source(self):
        template = json.loads((ROOT / 'data/evidence.json').read_text())['entries'][0]
        entries = []
        for page, beleg in [(68, '139'), (227, '139')]:
            entry = json.loads(json.dumps(template))
            entry['id'] = f'filing-p{page:03}-b{beleg}'
            entry['page_refs'] = [page]
            entry['filing_citations'][0]['viewer_page'] = page
            entry['filing_citations'][0]['beleg_number'] = beleg
            entry['quote'] = 'Dasselbe Zitat.'
            entry['sources'][0]['id'] = f'source-p{page:03}-b{beleg}'
            entries.append({'entry': entry})
        result, new_entries, sources = merge({'schema_version': 2, 'entries': []}, entries,
                                              {x['entry']['id'] for x in entries})
        self.assertEqual((new_entries, sources), (1, 1))
        self.assertEqual(result['entries'][0]['page_refs'], [68, 227])
        self.assertEqual(len(result['entries'][0]['filing_citations']), 2)

    def test_audit_checks_image_identity_and_exact_beleg(self):
        schema = json.loads((ROOT / 'data/evidence.schema.json').read_text())
        validator = Draft202012Validator({'$schema': schema['$schema'], '$defs': schema['$defs'], '$ref': '#/$defs/entry'})
        entry = json.loads((ROOT / 'data/evidence.json').read_text())['entries'][0]
        entry['page_refs'] = [52]
        entry['filing_citations'][0].update({'viewer_page': 52, 'beleg_number': '5', 'collection_date': '2026-05-21'})
        entry['sources'][0].update({'published_on': '2026-01-01', 'accessed_on': '2026-01-02'})
        entry['quote'] = 'Eine überprüfte Aussage.'
        content = b'valid image bytes'
        digest = hashlib.sha256(content).hexdigest()
        candidate = {'id': 'page-052-ref-5-01', 'viewer_page': 52, 'cited_beleg_number': '5', 'image_sha256': digest}
        record = {'candidate_id': candidate['id'], 'image_sha256': digest, 'image_quote_verified': True,
                  'image_citation_verified': True, 'entry': entry}
        with tempfile.TemporaryDirectory() as tmp:
            images = Path(tmp) / 'images'; images.mkdir()
            ocr = Path(tmp) / 'ocr'; ocr.mkdir()
            (images / 'page-052.webp').write_bytes(content)
            (ocr / 'page-052.txt').write_text('„Eine überprüfte Aussage.“ Materialsammlung 21.05.2026 '
                'Beleg Nr. 5: Tweet vom 01.01.2026, abgerufen am 02.01.2026')
            manifest = {'pages': [{'page': 52, 'sha256': digest}]}
            rows = audit_batch('01', [candidate], [record], manifest, validator, images, ocr)
            self.assertEqual(rows[0]['problems'], [])
            (images / 'page-051.webp').write_bytes(content)
            manifest['pages'].append({'page': 51, 'sha256': digest})
            record['entry']['page_refs'] = [51, 52]
            rows = audit_batch('01', [candidate], [record], manifest, validator, images, ocr)
            self.assertEqual(rows[0]['problems'], [])
            (images / 'page-050.webp').write_bytes(content)
            manifest['pages'].append({'page': 50, 'sha256': digest})
            record['entry']['page_refs'] = [50, 51, 52]
            rows = audit_batch('01', [candidate], [record], manifest, validator, images, ocr)
            self.assertEqual(rows[0]['problems'], [])
            record['entry']['page_refs'] = [52]
            record['entry']['filing_citations'][0]['beleg_number'] = '6'
            rows = audit_batch('01', [candidate], [record], manifest, validator, images, ocr)
            self.assertIn('beleg_reference_mismatch', rows[0]['problems'])


if __name__ == '__main__':
    unittest.main()

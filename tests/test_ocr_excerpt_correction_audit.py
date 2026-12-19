from filing_history import before_recheck_candidates
from test_database import historical_candidates
"""Hermetic public regression for eleven navigation-only OCR excerpt corrections."""
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / 'data/ocr_excerpt_11_correction_audit.json'
LEDGER = ROOT / 'data/ocr_candidates.json'
BASELINE = 'cb3d7de52215c5d0550dd1fd176ecbefcd94ea39d36565fcaa866b987dc29e34'
BASELINE_COMMIT = '455fb24c9adc9db4425b3a981d9954ddb9a558bc'
# The immutable digest freezes all eleven IDs, old/new hashes, original statuses
# and image hashes independently of the public audit file under test.
ENTRY_DIGEST = '2161fea2d2acfc51cadecbbe3da422b8903f680d9a89c752a32157159755bdff'
OTHER_ROWS_DIGEST = '0870e3a21c01631e17d354254b1c64551606abf50c762426122cce3ca9559e56'
CORRECTED_ROWS_METADATA_DIGEST = '1be066ff1dc279b359c7166c87c7823a0a66f04e910d1462d737aa4f5ce5d880'
OTHER_ROWS_AFTER_WAVE_ONE_DIGEST = '9b19c5c133f68e856bd63a1e3a39f9815ba5a8a752706fe1b465bf9080db8f54'
OTHER_ROWS_AFTER_WAVE_FIVE_DIGEST = 'fdfa83c82259dae8e54c2afe43c62cefafb9dd56306d451ece32381963431690'
OTHER_ROWS_AFTER_WAVE_SIX_DIGEST = 'd2e7f984d6f3d18387bfc149e6276d33264a171967dcc7e6ff9cc6512adba517'
OTHER_ROWS_AFTER_WAVE_SEVEN_DIGEST = '7399a6438d8ddf5df341f025dee20678ad4e706d38527c92b423577f61c66a77'
IDS = {
    'page-055-ref-42-01', 'page-141-ref-14-01', 'page-177-ref-286-01',
    'page-209-ref-28-02', 'page-351-ref-58-01', 'page-447-ref-471-01',
    'page-567-ref-182-02', 'page-208-ref-17-03', 'page-351-ref-58-02',
    'page-351-ref-58-03', 'page-351-ref-58-05',
}


def digest(value):
    return hashlib.sha256(value).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


class OcrExcerptCorrectionAuditTests(unittest.TestCase):
    def test_exact_quote_free_navigation_delta(self):
        text = AUDIT.read_text(encoding='utf-8')
        audit = json.loads(text)
        self.assertEqual(audit['scope'], 'navigation_only')
        self.assertEqual(audit['baseline_public_commit'], BASELINE_COMMIT)
        self.assertEqual(audit['baseline_public_file_sha256'], BASELINE)
        self.assertEqual(audit['unchanged_929_rows_canonical_sha256'], OTHER_ROWS_DIGEST)
        self.assertEqual(set(audit), {'schema_version', 'scope', 'baseline_public_commit',
                                     'baseline_public_file_sha256',
                                     'unchanged_929_rows_canonical_sha256',
                                     'private_gate_file_sha256',
                                     'private_review_file_sha256', 'entries'})
        self.assertEqual(set(audit['private_review_file_sha256']),
                         {'part_a_first_pass', 'part_a_second_qc',
                          'part_b_first_pass', 'part_b_second_qc'})
        for value in [audit['private_gate_file_sha256'],
                      *audit['private_review_file_sha256'].values()]:
            self.assertRegex(value, r'\A[0-9a-f]{64}\Z')
        self.assertNotRegex(text.lower(), r'beleg\s*(nr|nummer)|materialsammlung|local/|"(?:old|new)_excerpt"')
        entries = audit['entries']
        ids = [row['id'] for row in entries]
        self.assertEqual(len(ids), 11)
        self.assertEqual(set(ids), IDS)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(digest(canonical(entries)), ENTRY_DIGEST)
        ledger = before_recheck_candidates(json.loads(LEDGER.read_text(encoding='utf-8'))['entries'])
        self.assertEqual(len(ledger), 942)
        self.assertEqual(len({row['id'] for row in ledger}), len(ledger))
        by_id = {row['id']: row for row in ledger}
        promoted = {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/no_quote_promotion_wave1_release_audit.json').read_text())['entries']}
        self.assertEqual(len(promoted), 9)
        self.assertTrue(promoted.isdisjoint(IDS))
        wave2 = {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave2.json').read_text())['entries']}
        self.assertEqual(len(wave2), 17)
        wave3 = {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave3.json').read_text())['entries']}
        wave4 = {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave4.json').read_text())['entries']}
        wave5 = {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave5.json').read_text())['entries']}
        wave6 = {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave6.json').read_text())['entries']}
        wave7 = {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave7.json').read_text())['entries']}
        wave8 = {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave8.json').read_text())['entries']}
        wave10_ids = {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave10.json').read_text())['entries']}
        wave11_ids = {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave11.json').read_text())['entries']}
        pilot_ids = {row['candidate_id'] for name in ('multiquote_pilot_release.json', 'multiquote_wave9_release.json', 'fast_quote_wave10.json', 'fast_quote_wave11.json')
                     for row in json.loads((ROOT / 'data' / name).read_text())['entries']}
        self.assertEqual(digest(canonical(historical_candidates([row for row in ledger if row['id'] not in
                         IDS | promoted | wave2 | wave3 | wave4 | wave5 | wave6 | wave7 | wave8 | pilot_ids | {'page-429-ref-406-01', 'page-674-ref-355-02'}]))),
                         '6acf9e9160b08059897cd9c5ca41d21b265bb478d9f66bb85d108b2d5a17dac7')
        self.assertEqual(digest(canonical([{key: value for key, value in row.items()
                                            if key != 'ocr_excerpt'}
                                           for row in historical_candidates(ledger) if row['id'] in IDS - wave10_ids])),
                         'bdf5bde5137128995615c9963d911ab988e142bf873d9555658cc069dd9e705c')
        statuses = []
        for item in entries:
            self.assertEqual(set(item), {'id', 'old_excerpt_sha256', 'new_excerpt_sha256',
                                         'original_status', 'image_sha256'})
            row = by_id[item['id']]
            statuses.append(item['original_status'])
            self.assertRegex(item['old_excerpt_sha256'], r'\A[0-9a-f]{64}\Z')
            self.assertNotEqual(item['old_excerpt_sha256'], item['new_excerpt_sha256'])
            self.assertEqual(digest(row['ocr_excerpt'].encode('utf-8')),
                             item['new_excerpt_sha256'])
            self.assertEqual(row['status'], 'image_reviewed' if item['id'] in wave10_ids | wave11_ids | {r['candidate_id'] for r in json.loads((ROOT / 'data/final_quote_leads_release.json').read_text())['entries']} else item['original_status'])
            self.assertEqual(row['image_sha256'], item['image_sha256'])
        self.assertEqual(statuses.count('citation_checked'), 9)
        self.assertEqual(statuses.count('needs_adjudication'), 2)
        self.assertEqual(len(statuses), 11)


if __name__ == '__main__':
    unittest.main()

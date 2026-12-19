from filing_history import before_recheck_candidates, before_recheck_evidence
from test_database import historical_candidates
"""Public release attestation; does not depend on private review files."""
import hashlib
import copy
import json
from pathlib import Path
import sqlite3
import unittest

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / 'data/no_quote_promotion_wave1_release_audit.json'
APPROVED = ('page-062-ref-47-02', 'page-371-ref-301-02', 'page-401-ref-219-03',
            'page-133-ref-122-01', 'page-372-ref-276-03', 'page-138-ref-48-01',
            'page-331-ref-332-03', 'page-382-ref-198-02', 'page-590-ref-653-03')
BASELINE_EVIDENCE_SHA256 = '516028aed3b6ef67df8cf9305de59a45b7a798a30f7a53b0c16e4ffc5adbc3bf'
BASELINE_CANDIDATES_SHA256 = '77131403180d9da6f3a64f4c4d05cee45dd2887814b62cfb528dbe8307d1f515'
BASELINE_MANIFEST_SHA256 = 'aafe25e715b4cc2f61ec5aba88bbb50536eb1481f8d51992ddaf5e942781dd30'
BASELINE_OLD_ENTRIES_SHA256 = '2f097044c3f848c5fde082eafee417edde0fce7c4efeb410dec76afa31a98249'
BASELINE_OTHER_CANDIDATES_SHA256 = '8fc0643b6b06218f51e31ba96e074b8ce8a81687812252802737c7ab5190de93'
APPROVED_ENTRY_HASHES_SHA256 = 'b56b52e3749247efb6ef5854b4e27d4e73f990551c1222599a415cacdc7f68b7'
APPROVED_GATE_SHA256 = 'ff6e2a6e92a8250fcf888772de90eabeece7f3d95f402091a2dc333d56610c68'
APPROVED_AUDIT_RECORDS_SHA256 = '941f11b19a8731864187740305b236bc182a55df3dea1e013b912d6c40c81140'
OTHER_CANDIDATES_SHA256 = 'da45773a24928c8ed20bd0efb3d62c087c11e446ac50fd64f9b391eefb6a8039'
OTHER_CANDIDATES_AFTER_WAVE_SIX_SHA256 = 'f1e86320932ad19b6b423e520b9e5b88cad3d9a2cc8d738b7b3dbd2deca595c7'
OTHER_CANDIDATES_AFTER_WAVE_SEVEN_SHA256 = '54b7edc0b54950f884da7ed1052a766b97b1faaff6c0f47fe10bd41c047fae69'
BOUND_FIELDS = ('candidate_id', 'entry_id', 'old_candidate_status', 'new_candidate_status',
                'entry_canonical_sha256', 'quote_utf8_sha256', 'image_sha256_by_page',
                'first_pass_file_sha256', 'first_pass_decision_sha256', 'second_qc_file_sha256',
                'second_qc_row_sha256', 'gate_file_sha256', 'original_source_verification')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


class WaveOneReleaseTests(unittest.TestCase):
    def test_exact_baseline_and_active_export(self):
        audit = json.loads(AUDIT.read_text())
        evidence = before_recheck_evidence(json.loads((ROOT / 'data/evidence.json').read_text())['entries'])
        candidates = before_recheck_candidates(json.loads((ROOT / 'data/ocr_candidates.json').read_text())['entries'])
        manifest = ROOT / 'data/pages.json'
        self.assertEqual(hashlib.sha256(manifest.read_bytes()).hexdigest(), BASELINE_MANIFEST_SHA256)
        self.assertEqual(audit['baseline']['evidence_file_sha256'], BASELINE_EVIDENCE_SHA256)
        self.assertEqual(audit['baseline']['candidate_file_sha256'], BASELINE_CANDIDATES_SHA256)
        self.assertEqual(audit['baseline']['manifest_file_sha256'], BASELINE_MANIFEST_SHA256)
        rows = audit['entries']
        self.assertEqual(tuple(r['candidate_id'] for r in rows), APPROVED)
        self.assertEqual(len({r['entry_id'] for r in rows}), 9)
        self.assertEqual(digest([{key: row[key] for key in BOUND_FIELDS} for row in rows]),
                         APPROVED_AUDIT_RECORDS_SHA256)
        self.assertEqual(digest([r['entry_canonical_sha256'] for r in rows]), APPROVED_ENTRY_HASHES_SHA256)
        self.assertEqual(tuple(r['old_candidate_status'] for r in rows),
                         ('needs_adjudication',) * 3 + ('ocr_unverified',) + ('needs_adjudication',) * 5)
        old_evidence = copy.deepcopy(evidence[:519])
        # The historic baseline predates the sole metadata spelling correction.
        original = next(e for e in old_evidence if e['id'] == 'filing-p399-b255')
        self.assertEqual(original['actors'][0]['name'], 'Marie-Thérèse Kaiser')
        original['actors'][0]['name'] = 'Marie-Thérése Kaiser'
        self.assertEqual(original['sources'][0]['title'], 'Marie-Thérèse Kaiser: Beleg 255 (beschreibender Titel)')
        original['sources'][0]['title'] = 'Marie-Thérése Kaiser: Beleg 255 (beschreibender Titel)'
        # Restore the former ID only for the historical baseline digest.
        drossler = next(e for e in old_evidence if e['id'] == 'filing-p203-b29')
        self.assertEqual(drossler['actors'][0]['id'], 'christopher-droessler')
        self.assertEqual(drossler['sources'][0]['publisher_actor_id'], 'christopher-droessler')
        drossler['actors'][0]['id'] = drossler['sources'][0]['publisher_actor_id'] = 'christopher-drossler'
        wave2 = json.loads((ROOT / 'data/fast_quote_wave2.json').read_text())
        new_ids = {row['candidate_id'] for row in wave2['entries']}
        new_ids |= {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave3.json').read_text())['entries']}
        new_ids |= {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave4.json').read_text())['entries']}
        new_ids |= {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave5.json').read_text())['entries']}
        new_ids |= {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave6.json').read_text())['entries']}
        new_ids |= {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave7.json').read_text())['entries']}
        wave8_ids = {row['candidate_id'] for row in json.loads(
            (ROOT / 'data/fast_quote_wave8.json').read_text())['entries']}
        pilot_ids = {row['candidate_id'] for name in ('multiquote_pilot_release.json', 'multiquote_wave9_release.json', 'fast_quote_wave10.json', 'fast_quote_wave11.json')
                     for row in json.loads((ROOT / 'data' / name).read_text())['entries']}
        old_candidates = [c for c in candidates if c['id'] not in set(APPROVED) | new_ids | wave8_ids | pilot_ids | {'page-429-ref-406-01', 'page-674-ref-355-02'}]
        self.assertEqual(digest(old_evidence), audit['baseline']['unchanged_evidence_canonical_sha256'])
        self.assertEqual(digest(old_evidence), BASELINE_OLD_ENTRIES_SHA256)
        self.assertEqual(digest(historical_candidates(old_candidates)),
                         '90b6dfab6c87bd13424d1e0c1059c032558af28f9030bc952333d8bba5ce0fe9')
        self.assertEqual(len(old_candidates), 784)
        self.assertEqual(len(evidence), 831)
        self.assertEqual(len(candidates), 942)
        self.assertEqual(set(audit['excluded_adjust_ids']),
                         {'page-203-ref-6-02', 'page-245-ref-152-01', 'page-433-ref-231-02'})
        by_id = {c['id']: c for c in candidates}
        pages = {p['page']: p['sha256'] for p in json.loads(manifest.read_text())['pages']}
        gate_hash = audit['gate_file_sha256']
        self.assertEqual(gate_hash, APPROVED_GATE_SHA256)
        for row, entry in zip(rows, evidence[519:528]):
            with self.subTest(candidate=row['candidate_id']):
                self.assertEqual(entry['id'], row['entry_id'])
                self.assertEqual(entry['verification_status'], 'reviewed')
                self.assertTrue(all(source['verification'] == 'filing_only' for source in entry['sources']))
                self.assertEqual(digest(entry), row['entry_canonical_sha256'])
                self.assertEqual(hashlib.sha256(entry['quote'].encode()).hexdigest(), row['quote_utf8_sha256'])
                self.assertEqual((row['old_candidate_status'], row['new_candidate_status']),
                                 (row['baseline_candidate_status'], 'image_reviewed'))
                self.assertEqual(by_id[row['candidate_id']]['status'], 'image_reviewed')
                self.assertIsNone(by_id[row['candidate_id']].get('review_note'))
                self.assertIsNone(by_id[row['candidate_id']].get('reviewed_on'))
                self.assertEqual(row['gate_file_sha256'], gate_hash)
                self.assertEqual((row['first_pass_decision_sha256'], row['second_qc_row_sha256'], row['qc'], row['gate']),
                                 (row['approved_first_pass_decision_sha256'], row['approved_second_qc_row_sha256'], 'pass', 'approve'))
                self.assertEqual(row['original_source_verification'], 'filing_only')
                for page, sha in row['image_sha256_by_page'].items():
                    self.assertEqual(pages[int(page)], sha)
        serialized = AUDIT.read_text()
        self.assertNotIn('local/', serialized)
        self.assertNotIn('reason', serialized.lower())
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 1019)
            for row in rows:
                self.assertEqual(db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                                            (row['candidate_id'],)).fetchone(), ('image_reviewed', None, None))
                self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?',
                                            (row['entry_id'],)).fetchone()[0],
                                 next(e['quote'] for e in evidence if e['id'] == row['entry_id']))

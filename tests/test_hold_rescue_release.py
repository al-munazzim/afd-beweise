from filing_history import before_recheck_candidates, before_recheck_evidence
"""Public-only regression for the two image-resolved historical holds."""
import hashlib
import json
from pathlib import Path
import sqlite3
import unittest

ROOT = Path(__file__).resolve().parents[1]
IDS = {'page-457-ref-149-01': 'filing-p457-b149',
       'page-566-ref-814-01': 'filing-p566-b814'}
HISTORICAL_SHA = '0905e1270a54ea6229dc1a3ea794194fa419378ac7156b557344a3314d246b85'
BASELINE_EVIDENCE_CANONICAL_SHA = '5c33d3f792bae0aaf6b05e1a79ec0a4fa2bd7a964584a8d3b9d3a2d32221eb69'
BASELINE_CANDIDATES_CANONICAL_SHA = '6813498dfd6565999b11c74e4e65043c2384a81b2ca3b219c2498637768daedc'


def load(name):
    return json.loads((ROOT / 'data' / f'{name}.json').read_text(encoding='utf-8'))


def canonical_sha(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


class HoldRescueReleaseTests(unittest.TestCase):
    def test_exact_quote_free_override_and_public_findings(self):
        release = load('hold_rescue_release')
        historical = ROOT / 'data/final_quote_leads_release.json'
        self.assertEqual(hashlib.sha256(historical.read_bytes()).hexdigest(), HISTORICAL_SHA)
        self.assertEqual(release['historical_release_sha256'], HISTORICAL_SHA)
        self.assertEqual(release['original_source_verification'], 'filing_only')
        self.assertNotIn('"quote"', json.dumps(release))
        self.assertNotIn('local/', json.dumps(release))
        rows = release['entries']
        self.assertEqual(len(rows), len(IDS))
        self.assertEqual({row['candidate_id']: row['entry_id'] for row in rows}, IDS)
        self.assertEqual(len({row['entry_id'] for row in rows}), len(rows))
        self.assertEqual({row['candidate_id'] for row in rows},
                         {row['candidate_id'] for row in load('final_quote_leads_release')['holds']}
                         & set(IDS))
        evidence = before_recheck_evidence(load('evidence')['entries'])
        self.assertEqual(len(evidence), 831)
        self.assertEqual([row['id'] for row in evidence[743:745]], list(IDS.values()))
        self.assertEqual(len({row['id'] for row in evidence}), len(evidence))
        self.assertEqual(canonical_sha(evidence[:743]), BASELINE_EVIDENCE_CANONICAL_SHA)
        candidates = {row['id']: row for row in before_recheck_candidates(load('ocr_candidates')['entries'])}
        restored = [dict(row) for row in candidates.values() if row['id'] not in {'page-429-ref-406-01', 'page-674-ref-355-02'}]
        from test_database import HOLD_RESCUE_BASELINE
        for row in restored:
            row.update(HOLD_RESCUE_BASELINE.get(row['id'], {}))
        self.assertEqual(canonical_sha(restored), BASELINE_CANDIDATES_CANONICAL_SHA)
        pages = {row['page']: row['sha256'] for row in load('pages')['pages']}
        for row in rows:
            cid, eid = row['candidate_id'], row['entry_id']
            entry = next(item for item in evidence if item['id'] == eid)
            self.assertEqual((candidates[cid]['status'], candidates[cid].get('review_note'),
                              candidates[cid].get('reviewed_on')), ('image_reviewed', None, None))
            self.assertEqual((candidates[cid]['viewer_page'], candidates[cid]['beleg_number']),
                             (row['citation_page'], row['beleg_number']))
            self.assertEqual(entry['page_refs'], row['page_refs'])
            self.assertEqual(entry['filing_citations'][0]['viewer_page'], row['citation_page'])
            self.assertEqual(entry['filing_citations'][0]['beleg_number'], row['beleg_number'])
            self.assertEqual(row['image_sha256_by_page'],
                             {str(p): pages[p] for p in row['image_pages']})
            self.assertEqual(hashlib.sha256(entry['quote'].encode()).hexdigest(), row['quote_sha256'])
            self.assertTrue(all(source['verification'] == 'filing_only' for source in entry['sources']))
            self.assertFalse(any(old['quote'] == entry['quote'] for old in evidence[:743]))
            actor = entry['actors'][0]
            self.assertEqual({(old_actor['kind'], old_actor['name']) for old in evidence[:743]
                              for old_actor in old['actors'] if old_actor['id'] == actor['id']},
                             {(actor['kind'], actor['name'])})
            self.assertEqual(entry['topics'], [])
            source = entry['sources'][0]
            matches = [old_source for old in evidence[:743] for old_source in old['sources']
                       if old_source['id'] == source['id']]
            if eid == 'filing-p566-b814':
                self.assertEqual(matches, [source])
            else:
                self.assertEqual(matches, [])
        self.assertEqual(evidence[744]['sources'],
                         next(item for item in evidence[:743] if item['id'] == 'filing-p184-b174')['sources'])
        with sqlite3.connect(f'file:{ROOT / "data/afd.sqlite"}?mode=ro', uri=True) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 1039)
            for cid, eid in IDS.items():
                self.assertEqual(db.execute('SELECT status,review_note,reviewed_on FROM ocr_candidates WHERE id=?',
                                            (cid,)).fetchone(), ('image_reviewed', None, None))
                self.assertEqual(db.execute('SELECT quote FROM evidence WHERE id=?', (eid,)).fetchone()[0],
                                 next(item['quote'] for item in evidence if item['id'] == eid))


if __name__ == '__main__':
    unittest.main()

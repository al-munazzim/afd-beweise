"""Public-only aggregate checks; no dependency on private review files."""
import collections
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'data'


def load(name):
    return json.loads((ROOT / f'{name}.json').read_text(encoding='utf-8'))


class OcrTriageCloseoutTests(unittest.TestCase):
    def test_inventory_and_released_dispositions(self):
        report = load('ocr_triage_closeout')
        current = report['current_public_inventory']
        original = report['original_455']
        candidates = load('ocr_candidates')['entries']
        evidence = load('evidence')['entries']
        inventory = load('ocr_inventory')
        rescued = load('hold_rescue_release')['entries']
        self.assertEqual(len(evidence), current['findings'])
        self.assertEqual(len(candidates), current['selected_ocr_anchors'])
        self.assertEqual(dict(collections.Counter(row['status'] for row in candidates)),
                         current['ledger_statuses'])
        # The private historical worklist is optional in a fresh clone; its public
        # 455-ID status snapshot is checked against the exact released deltas below.
        self.assertEqual(sum(current['ledger_statuses'].values()), len(candidates))
        qc = {row['page'] for row in load('page_scans')['scans']}
        single = {row['page'] for row in load('page_single_read_sightings')['sightings']}
        self.assertFalse(qc & single)
        self.assertEqual(len(qc), current['page_sightings_independently_qc_audited'])
        self.assertEqual(len(single), current['page_sightings_single_read'])
        self.assertEqual(len(qc | single), current['page_sightings'])
        self.assertEqual(len(load('page_reviews')['completed_pages']), current['fully_reviewed_pages'])
        self.assertEqual(len(load('pages')['pages']), current['pages'])
        self.assertEqual(current['raw_ocr_anchors'], sum(
            row['ocr_anchor_count'] for row in inventory['pages']))
        discovered = load('page_discovery_242a_quote_audit')['entries']
        evidence_ids = {row['id'] for row in evidence}
        self.assertEqual(len(discovered), current['image_discovered_findings_in_findings'])
        self.assertTrue(all(row['entry_id'] in evidence_ids for row in discovered))

        self.assertEqual(original['baseline_private_triage_verdicts'], {
            'quote_candidate': 188, 'no_quote_valid': 188, 'needs_adjudication': 57,
            'existing_evidence_duplicate': 11, 'ocr_false_positive': 5,
            'citation_without_quote': 3, 'hold': 3})
        self.assertEqual(sum(original['baseline_private_triage_verdicts'].values()), original['total'])
        self.assertEqual(original['total'], 455)
        self.assertEqual(original['before_recheck'], {
            'image_reviewed': 182, 'citation_checked': 231,
            'needs_adjudication': 38, 'ocr_unverified': 2, 'rejected': 2})
        self.assertEqual(sum(original['before_recheck'].values()), original['total'])
        self.assertEqual({row['candidate_id']: row['entry_id'] for row in rescued}, {
            'page-457-ref-149-01': 'filing-p457-b149',
            'page-566-ref-814-01': 'filing-p566-b814'})
        historical_hold_ids = {row['candidate_id'] for row in load('final_quote_leads_release')['holds']}
        self.assertTrue({row['candidate_id'] for row in rescued} <= historical_hold_ids)
        self.assertTrue({row['candidate_id'] for row in rescued} <=
                        {row['id'] for row in candidates if row['status'] == 'image_reviewed'})
        self.assertEqual(original['before_recheck']['image_reviewed'] - len(rescued), 180)
        self.assertEqual(original['before_recheck']['needs_adjudication'] + len(rescued), 40)
        recheck = load('filing_recheck_271')['entries']
        delta = collections.Counter(original['before_recheck'])
        live = {r['id']: r['status'] for r in candidates}
        for row in recheck:
            delta[row['previous_status']] -= 1
            delta[live[row['candidate_id']]] += 1
        self.assertEqual(+delta, original['current_public_ledger_statuses'])
        for status, count in (+delta).items():
            self.assertLessEqual(count, current['ledger_statuses'][status])
        leads = original['quote_candidate_followup']
        self.assertEqual(leads['baseline'], original['baseline_private_triage_verdicts']['quote_candidate'])
        self.assertEqual(leads['public_image_reviewed'] + leads['not_promoted'], leads['baseline'])
        lead_release = load('final_quote_leads_release')
        historical_holds = {row['candidate_id'] for row in lead_release['holds']}
        rescued_ids = {row['candidate_id'] for row in rescued}
        live_holds = historical_holds - rescued_ids
        self.assertEqual(len(historical_holds), 23)  # immutable release snapshot
        self.assertEqual(len(live_holds), leads['specific_holds'])
        self.assertEqual(len(lead_release['not_quote']), leads['not_quote_in_final_sweep'])
        self.assertEqual(leads['public_image_reviewed'], 166)
        self.assertEqual(leads['not_promoted'], leads['specific_holds'] + leads['not_quote_in_final_sweep'])

        adjudication = original['needs_adjudication_followup']
        self.assertEqual(adjudication['baseline'],
                         original['baseline_private_triage_verdicts']['needs_adjudication'])
        waves = [load(name) for name in ('adjudication_final_wave1',
                                         'adjudication_short_release',
                                         'adjudication_final_wave2')]
        promoted = [row for wave in waves for row in wave['entries']]
        self.assertEqual(len({row['candidate_id'] for row in promoted}), len(promoted))
        new = [row for row in promoted if row.get('disposition') != 'existing_finding_citation_added']
        self.assertEqual(len(new), adjudication['new_finding_anchor_promotions'])
        self.assertEqual(sum(len(row['entry_ids']) for row in new), adjudication['new_findings'])
        self.assertEqual(len(promoted) - len(new), adjudication['existing_finding_citation_coverage'])
        self.assertEqual(sum(len(wave.get('not_quote_in_filing', [])) for wave in waves),
                         adjudication['no_independent_full_printed_quote'])
        self.assertEqual(sum(len(wave['holds']) for wave in waves), adjudication['specific_holds'])
        self.assertEqual(adjudication['baseline'], sum((
            adjudication['new_finding_anchor_promotions'],
            adjudication['existing_finding_citation_coverage'],
            adjudication['no_independent_full_printed_quote'],
            adjudication['specific_holds'])))
        adjudication_hold_ids = {row['candidate_id'] for wave in waves for row in wave['holds']}
        self.assertEqual(len(adjudication_hold_ids), adjudication['specific_holds'])
        self.assertFalse(live_holds & adjudication_hold_ids)
        self.assertEqual(original['concrete_blocked_cases'],
                         len(live_holds | adjudication_hold_ids) + original['other_baseline_holds'])
        self.assertEqual(original['concrete_blocked_cases'], 44)
        by_id = {row['id']: row['status'] for row in candidates}
        by_id.update({r['candidate_id']: r['previous_status'] for r in recheck})
        self.assertTrue(all(by_id[row['candidate_id']] == 'image_reviewed' for row in promoted))
        self.assertTrue(all(by_id[row['candidate_id']] != 'image_reviewed'
                            for wave in waves for row in wave['holds']))

    def test_report_contains_no_private_identifiers_or_quotes(self):
        text = (ROOT / 'ocr_triage_closeout.json').read_text(encoding='utf-8')
        for marker in ('local/', 'page-0', 'sha256', '"quote"', '"candidate_id"', '"entry_id"'):
            self.assertNotIn(marker, text)


if __name__ == '__main__':
    unittest.main()

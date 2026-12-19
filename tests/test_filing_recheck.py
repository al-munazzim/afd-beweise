import collections
import json
from pathlib import Path
import unittest

DATA = Path(__file__).resolve().parents[1] / 'data'


def load(name):
    return json.loads((DATA / (name + '.json')).read_text())


class FilingRecheck(unittest.TestCase):
    def test_exact_printed_suffix(self):
        rows = {r['id']: r for r in load('ocr_candidates')['entries']}
        self.assertEqual(rows['page-360-ref-357-01']['beleg_number'], '357*')

    def test_decisions_cover_exact_occurrences(self):
        rows = load('filing_recheck_271')['entries']
        anchors = {r['id']: r for r in load('ocr_candidates')['entries']}
        evidence = {r['id']: r for r in load('evidence')['entries']}
        summary = load('ocr_triage_closeout')['filing_recheck_271']
        self.assertEqual(len(rows), 271)
        self.assertEqual(len({r['candidate_id'] for r in rows}), 271)
        self.assertEqual(collections.Counter(r['decision'] for r in rows), summary['decisions'])
        new = []
        for row in rows:
            anchor = anchors[row['candidate_id']]
            decision = row['decision']
            expected = {'hold': 'needs_adjudication', 'not_quote_in_filing': 'citation_checked',
                        'new_findings': 'image_reviewed', 'already_covered': 'image_reviewed'}
            self.assertEqual(anchor['status'], expected[decision])
            self.assertEqual(bool(row['entry_ids']), anchor['status'] == 'image_reviewed')
            if decision == 'new_findings':
                new.extend(row['entry_ids'])
            for eid in row['entry_ids']:
                self.assertIn((anchor['viewer_page'], anchor['beleg_number']),
                              {(c['viewer_page'], c['beleg_number']) for c in evidence[eid]['filing_citations']})
                self.assertTrue(all(s['verification'] == 'filing_only' for s in evidence[eid]['sources']))
        self.assertEqual(len(new), len(set(new)))
        self.assertEqual(len(new), summary['new_findings'])
        self.assertEqual({a['id']: a['distinct_from'] for a in anchors.values() if 'distinct_from' in a},
                         {'page-567-ref-182-03': 'page-567-ref-182-02',
                          'page-208-ref-17-04': 'page-208-ref-17-03'})

import json
from pathlib import Path
import tempfile
import unittest

from scripts.extract_candidates import candidates_for_page
from scripts.index_ocr_candidates import citation_excerpt, inventory_from_candidates, reviewed_ids, select

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / 'data/pages.json').read_text())


class CandidateWorkflowTests(unittest.TestCase):
    def test_selects_distinct_pages_and_never_repeats_indexed_ids(self):
        rows = [
            {'id': f'page-{page:03}-ref-{number}-01', 'viewer_page': page,
             'cited_beleg_number': str(number), 'image_sha256': MANIFEST['pages'][page - 1]['sha256'],
             'ocr_context': f'Materialsammlung 21.05.2026 Beleg Nr. {number}: Quelle vom 01.01.2026, abgerufen am 02.01.2026'}
            for page, number in [(100, 1), (100, 2), (101, 3), (102, 4), (103, 5)]
        ]
        inventory = inventory_from_candidates(MANIFEST, rows)
        public = {'entries': []}
        empty = {'entries': []}
        first, selected = select(rows, public, empty, inventory, 2, 'run-one')
        self.assertEqual([x['viewer_page'] for x in selected], [100, 101])
        self.assertEqual(len({x['id'] for x in selected}), 2)
        second, next_two = select(rows, public, first, inventory, 2, 'run-two')
        self.assertEqual([x['viewer_page'] for x in next_two], [102, 103])
        self.assertEqual(len({x['id'] for x in second['entries']}), 4)
        third, revisited = select(rows, public, second, inventory, 1, 'run-three')
        self.assertEqual(revisited[0]['viewer_page'], 100)
        self.assertNotEqual(revisited[0]['id'], selected[0]['id'])
        self.assertEqual(len(third['entries']), 5)

    def test_large_batch_reuses_page_only_after_spreading_over_distinct_pages(self):
        rows = [
            {'id': f'page-{page:03}-ref-{number}-01', 'viewer_page': page,
             'cited_beleg_number': str(number), 'image_sha256': MANIFEST['pages'][page - 1]['sha256'],
             'ocr_context': f'Beleg Nr. {number}: Schriftsatzquelle vom 01.01.2026'}
            for page, number in [(100, 1), (100, 2), (101, 3)]
        ]
        _, selected = select(rows, {'entries': []}, {'entries': []},
                             inventory_from_candidates(MANIFEST, rows), 3, 'three-anchors')
        self.assertEqual([x['id'] for x in selected], [rows[0]['id'], rows[2]['id'], rows[1]['id']])
        self.assertEqual(len({x['id'] for x in selected}), 3)

    def test_large_batch_prefers_distinct_beleg_numbers_across_pages(self):
        rows = [
            {'id': f'page-{page:03}-ref-{number}-01', 'viewer_page': page,
             'cited_beleg_number': str(number), 'image_sha256': MANIFEST['pages'][page - 1]['sha256'],
             'ocr_context': f'Beleg Nr. {number}: Schriftsatzquelle vom 01.01.2026'}
            for page, number in [(100, 1), (101, 1), (102, 2), (103, 3)]
        ]
        _, selected = select(rows, {'entries': []}, {'entries': []},
                             inventory_from_candidates(MANIFEST, rows), 3, 'three-distinct-refs')
        self.assertEqual([x['beleg_number'] for x in selected], ['1', '2', '3'])

    def test_ocr_excerpt_is_not_a_verified_quote(self):
        row = {'cited_beleg_number': '42', 'ocr_context': '„ein ungesichertes Zitat“\n\nBeleg Nr. 42: OCR-Quelle vom 01.01.2026, abgerufen am 02.01.2026'}
        excerpt = citation_excerpt(row)
        assert excerpt is not None
        self.assertTrue(excerpt.startswith('Beleg Nr. 42:'))
        self.assertNotIn('ungesichertes Zitat', excerpt)

    def test_repeated_beleg_citation_uses_exact_raw_anchor_ordinal(self):
        lines = [f'Materialsammlung Beleg Nr. 58: Tweet vom {date}, abgerufen am 10.12.2025.'
                 for date in ('04.02.2025', '18.04.2025', '03.07.2025', '31.07.2025')]
        text = '\n\n'.join(lines)
        page = MANIFEST['pages'][350]
        rows = list(candidates_for_page(351, text, page))
        self.assertEqual([r['id'] for r in rows],
                         [f'page-351-ref-58-{i:02d}' for i in range(1, 5)])
        for row, date in zip(rows, ('04.02.2025', '18.04.2025', '03.07.2025', '31.07.2025')):
            with self.subTest(id=row['id']):
                excerpt = citation_excerpt(row)
                assert excerpt is not None
                self.assertIn('Tweet vom ' + date, excerpt)
                for other in ('04.02.2025', '18.04.2025', '03.07.2025', '31.07.2025'):
                    if other != date:
                        self.assertNotIn('Tweet vom ' + other, excerpt)

    def test_clipped_context_uses_450_offset_and_ignores_alphanumeric_neighbor(self):
        text = ('Vorbemerkung ' * 40 + '\n\n'
                'Beleg Nr. 12: Andere Quelle vom 01.01.2025.\n\n'
                'Beleg Nr. 58: Tweet vom 18.04.2025.\n\n'
                'Beleg Nr. 58a: Separater Beleg vom 19.04.2025.\n\n'
                'Beleg Nr. 58: Tweet vom 03.07.2025.')
        rows = list(candidates_for_page(351, text, MANIFEST['pages'][350]))
        self.assertEqual([r['id'] for r in rows],
                         ['page-351-ref-12-01', 'page-351-ref-58-02', 'page-351-ref-58-03'])
        first, second = citation_excerpt(rows[1]), citation_excerpt(rows[2])
        assert first is not None and second is not None
        self.assertIn('Tweet vom 18.04.2025', first)
        self.assertIn('Tweet vom 03.07.2025', second)
        self.assertNotIn('Separater Beleg', first)
        alpha = {'id': 'page-351-ref-58a-03', 'cited_beleg_number': '58a',
                 'ocr_context': 'Beleg Nr. 58: Numerisch vom 18.04.2025.\n\n'
                                'Beleg Nr. 58a: Alphanumerisch vom 19.04.2025.'}
        alpha_excerpt = citation_excerpt(alpha)
        assert alpha_excerpt is not None
        self.assertIn('Alphanumerisch vom 19.04.2025', alpha_excerpt)

    def test_same_line_second_anchor_starts_at_own_label_and_stays_bounded(self):
        text = ('Beleg Nr. 12: vorherige Quelle vom 01.01.2025.\n'
                'Beleg Nr. 58: erster Tweet vom 18.04.2025. '
                'Beleg Nr. 58: zweiter Tweet vom 03.07.2025. ' + 'Zusatz ' * 70)
        rows = list(candidates_for_page(351, text, MANIFEST['pages'][350]))
        excerpt = citation_excerpt(rows[2])
        assert excerpt is not None
        self.assertTrue(excerpt.startswith('Beleg Nr. 58: zweiter Tweet'), excerpt)
        self.assertNotIn('vorherige Quelle', excerpt)
        self.assertNotIn('erster Tweet', excerpt)
        self.assertLessEqual(len(excerpt), 320)
        compact = list(candidates_for_page(351,
            'Beleg Nr. 58: erster. Beleg Nr. 58: ' + 'X' * 500,
            MANIFEST['pages'][350]))
        compact_excerpt = citation_excerpt(compact[1])
        assert compact_excerpt is not None
        self.assertTrue(compact_excerpt.startswith('Beleg Nr. 58: XXX'))
        self.assertLessEqual(len(compact_excerpt), 320)
        unbroken = citation_excerpt({'cited_beleg_number': '58',
            'ocr_context': 'Y' * 310 + 'Beleg Nr. 58: ' + 'X' * 210})
        assert unbroken is not None
        self.assertLessEqual(len(unbroken), 320)

    def test_long_same_line_prefix_keeps_own_citation_label(self):
        text = ('Vorheriger OCR-Rand ' + 'Störtext ' * 45
                + 'Beleg Nr. 58: Eigene Quelle vom 03.07.2025. '
                + 'Beleg Nr. 59: Fremde Quelle vom 04.07.2025.')
        rows = list(candidates_for_page(351, text, MANIFEST['pages'][350]))
        excerpt = citation_excerpt(rows[0])
        assert excerpt is not None
        self.assertIn('Beleg Nr. 58: Eigene Quelle', excerpt)
        self.assertNotIn('Störtext', excerpt)
        self.assertNotIn('Beleg Nr. 59', excerpt)
        self.assertLessEqual(len(excerpt), 320)

    def test_same_line_first_anchor_stops_before_next_citation(self):
        text = ('Beleg Nr. 58: erster Tweet vom 18.04.2025. '
                'Beleg Nr. 59: zweiter Tweet vom 03.07.2025.')
        rows = list(candidates_for_page(351, text, MANIFEST['pages'][350]))
        self.assertEqual(len(rows), 2)
        first, second = [citation_excerpt(row) for row in rows]
        assert first is not None and second is not None
        self.assertIn('erster Tweet vom 18.04.2025', first)
        self.assertNotIn('Beleg Nr. 59', first)
        self.assertNotIn('03.07.2025', first)
        self.assertTrue(second.startswith('Beleg Nr. 59: zweiter Tweet'), second)
        self.assertNotIn('18.04.2025', second)

    def test_explicit_local_review_exclusion_skips_exact_ids_before_indexing(self):
        rows = [
            {'id': f'page-{page:03}-ref-{page}-01', 'viewer_page': page,
             'cited_beleg_number': str(page), 'image_sha256': MANIFEST['pages'][page - 1]['sha256'],
             'ocr_context': f'Beleg Nr. {page}: Beitrag vom 01.01.2026 und Quelle im Schriftsatz'}
            for page in (100, 101, 102, 103)
        ]
        with tempfile.TemporaryDirectory() as temp:
            reviews = Path(temp)
            (reviews / 'old.decisions.json').write_text(json.dumps({'entries': [{'candidate_id': rows[0]['id']}]}) + '\n')
            (reviews / 'batch-01.review.json').write_text(json.dumps([{'candidate_id': rows[1]['id']}]) + '\n')
            excluded = reviewed_ids(reviews)
            self.assertEqual(excluded, {rows[0]['id'], rows[1]['id']})
            _, selected = select(rows, {'entries': []}, {'entries': []},
                                 inventory_from_candidates(MANIFEST, rows), 2, 'new-batch', excluded)
            self.assertEqual([x['id'] for x in selected], [rows[2]['id'], rows[3]['id']])

    def test_reserved_and_recorded_ids_excluded_without_excluding_other_page_ids(self):
        with tempfile.TemporaryDirectory() as temp:
            reviews = Path(temp)
            (reviews/'ocr-batch-old.worklist.json').write_text(json.dumps({
                'entries': [{'candidate_id': 'page-100-ref-1-01'}]}))
            (reviews/'batch-01.worklist.json').write_text(json.dumps([
                {'id': 'page-101-ref-1-01'}]))
            (reviews/'full-quote.worklist.json').write_text(json.dumps({
                'entries': [{'id': 'public-evidence-id', 'page_refs': [100]}]}))
            runs = reviews/'process_runs.json'
            runs.write_text(json.dumps({'runs': [{'decisions': [
                {'candidate_id': 'page-102-ref-1-01'}]}]}))
            self.assertEqual(reviewed_ids(reviews, runs), {
                'page-100-ref-1-01', 'page-101-ref-1-01', 'page-102-ref-1-01'})
            (reviews/'ocr-batch-broken.worklist.json').write_text('{')
            with self.assertRaises(json.JSONDecodeError):
                reviewed_ids(reviews, runs)

    def test_nested_no_quote_anchor_recheck_excludes_exact_ids(self):
        with tempfile.TemporaryDirectory() as temp:
            reviews = Path(temp)
            path = reviews / 'no-quote-anchor-recheck-455.worklist.json'
            path.write_text(json.dumps({'schema_version': 1,
                'purpose': 'private no-public-quote OCR anchor image recheck; no publication or status change',
                'total_anchors': 2, 'total_parts': 1, 'parts': [{'part': 1, 'entries': [
                    {'id': 'page-100-ref-58-01'}, {'id': 'page-100-ref-58-02'}]}]}))
            self.assertEqual(reviewed_ids(reviews),
                             {'page-100-ref-58-01', 'page-100-ref-58-02'})
            path.write_text(json.dumps({'schema_version': 1, 'parts': [{'entries': [{}]}]}))
            with self.assertRaises(ValueError):
                reviewed_ids(reviews)

    def test_nested_recheck_rejects_empty_zero_total_worklist(self):
        with tempfile.TemporaryDirectory() as temp:
            reviews = Path(temp)
            path = reviews / 'no-quote-anchor-recheck-455.worklist.json'
            path.write_text(json.dumps({
                'schema_version': 1,
                'purpose': 'private no-public-quote OCR anchor image recheck; no publication or status change',
                'total_anchors': 0, 'total_parts': 0, 'parts': []}))
            with self.assertRaises(ValueError):
                reviewed_ids(reviews)

    def test_nested_recheck_requires_complete_ordered_nonempty_parts(self):
        with tempfile.TemporaryDirectory() as temp:
            reviews = Path(temp)
            path = reviews / 'no-quote-anchor-recheck-455.worklist.json'
            base = {'schema_version': 1,
                    'purpose': 'private no-public-quote OCR anchor image recheck; no publication or status change',
                    'total_anchors': 2, 'total_parts': 2}
            ids = ['page-100-ref-58-01', 'page-100-ref-58-02']
            for ordinals in ([1, 1], [1, 3], [2, 1], [1, None]):
                with self.subTest(ordinals=ordinals):
                    parts = [{'entries': [{'id': ident}], **({'part': n} if n is not None else {})}
                             for n, ident in zip(ordinals, ids)]
                    path.write_text(json.dumps({**base, 'parts': parts}))
                    with self.assertRaises(ValueError):
                        reviewed_ids(reviews)
            with self.subTest(empty_part=True):
                path.write_text(json.dumps({**base, 'total_anchors': 1,
                    'parts': [{'part': 1, 'entries': [{'id': ids[0]}]},
                              {'part': 2, 'entries': []}]}))
                with self.assertRaises(ValueError):
                    reviewed_ids(reviews)
            path.write_text(json.dumps({**base, 'parts': [
                {'part': 1, 'entries': [{'id': ids[0]}]},
                {'part': 2, 'entries': [{'id': ids[1]}]}]}))
            self.assertEqual(reviewed_ids(reviews), set(ids))


if __name__ == '__main__':
    unittest.main()

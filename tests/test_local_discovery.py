import unittest
from scripts.discover_quotes import blocks, normal
from scripts.match_existing_evidence import rank
from scripts.benchmark_discovery import benchmark
from scripts.extract_quote_crops import locate


def entry(i, p, q):
    return dict(id=i, page_refs=[p], quote=q, notes='', filing_citations=[{'viewer_page': p, 'beleg_number': '4'}])


class Discovery(unittest.TestCase):
    def test_boundary_and_single_word(self):
        rows = blocks({1: 'Er schrieb: „Ein langer Bei-\nspieltext mit',
                       2: 'Seite 2\nFortsetzung.“\n\nBeleg Nr. 4: A\n\n(5) „Beispiel“\n\nBeleg Nr. 6: B'})
        self.assertEqual([r['pages'] for r in rows], [[1, 2], [2]])
        self.assertEqual(normal(rows[0]['text']), 'einlangerbeispieltextmitfortsetzung')
        self.assertEqual(rows[1]['label'], '6')

    def test_no_swallowing_next_quote(self):
        rows = blocks({1: '„Fehlt ein Ende\n\n„Neuer eigenständiger Satz.“\n\nBeleg Nr. 357*: X'})
        self.assertEqual(rows[-1]['text'], 'Neuer eigenständiger Satz.')
        self.assertEqual(rows[-1]['label'], '357*')

    def test_citation_stops_at_next_quote_opener(self):
        for pair in ('„“', '""', '»«', '«»'):
            with self.subTest(pair=pair):
                text = f'„Erster Satz.“\n\n{pair[0]}Zweiter Satz.{pair[1]}\n\nBeleg Nr. 4: X'
                first, second = blocks({1: text})
                self.assertIsNone(first['label'])
                self.assertIsNone(first['source_page'])
                self.assertEqual(second['label'], '4')
                self.assertEqual(second['source_page'], 1)

    def test_benchmark_reassigns_shared_best_match(self):
        q = 'Ein langer Satz mit mehreren Worten.'
        rows = blocks({1: f'„{q}“', 2: '„Ein langer Satz mit mehreren Orten.“'})
        flexible = entry('a', 1, q)
        flexible['page_refs'] = [1, 2]
        hidden = [flexible, entry('b', 1, q)]
        result, hits = benchmark(rows, hidden, 2, selected=hidden)
        self.assertEqual(result['hidden']['found'], 2)
        self.assertEqual([h['block'] for h in hits], [rows[1]['id'], rows[0]['id']])

    def test_not_just_page_or_wording(self):
        q = 'Ein langer Text über ein sehr konkretes Beispiel.'
        rows = blocks({1: f'„{q}“\n\nBeleg Nr. 4: A\n\n„Ein anderes Thema.“\n\nBeleg Nr. 5: B',
                       2: f'„{q}“\n\nBeleg Nr. 4: C'})
        ranked = rank(rows, [entry('a', 1, q)])
        self.assertEqual(len(ranked), 3)
        self.assertEqual(sum(r['bucket'] == 'likely_known' for r in ranked), 1)
        self.assertEqual(sum(r['bucket'] == 'overlap' for r in ranked), 1)

    def test_benchmark_hides_and_matches_once(self):
        q = 'Der Satz mit mehreren Worten steht auch im Dokument.'
        rows = blocks({1: f'„{q}“\n\nBeleg Nr. 4: X'})
        result, hits = benchmark(rows, [entry('a', 1, q), entry('b', 1, q)], 2)
        self.assertEqual(result['hidden']['found'], 1)
        self.assertEqual(len(hits), 2)
        self.assertEqual(result['hidden']['queue_hits'], 1)

    def test_overlap_detects_partial_and_flags_same_label(self):
        q = 'Ein ausreichender Text für die Wiedererkennung eines Ausschnitts'
        e = entry('x', 1, 'Eine sehr lange Vorrede zum eigentlichen Kern: ' + q)
        rows = blocks({1: f'„{q}“\n\nBeleg Nr. 4: Text'})
        self.assertEqual(rank(rows, [e])[0]['bucket'], 'overlap')
        self.assertEqual(rank(rows, [e, entry('x2', 1, q)])[0]['bucket'], 'overlap')

    def test_short_lane_prioritizes_direct_source_not_prose(self):
        rows = blocks({1: '„Wort“\n\nBeleg Nr. 4: A',
                       2: 'Mit „Wort“ bezeichnet er etwas.\n\nBeleg Nr. 5: B'})
        direct, embedded = rank(rows, [])
        self.assertGreaterEqual(direct['priority'], 95)
        self.assertLess(embedded['priority'], 95)
        self.assertEqual(direct['pages'], [1])

    def test_short_lane_does_not_promote_known_fragment(self):
        rows = blocks({1: '„Beispiel“\n\nBeleg Nr. 4: A'})
        known = entry('x', 1, 'Ein Beispiel für einen längeren Satz')
        self.assertEqual(rank(rows, [known])[0]['bucket'], 'overlap')

    def test_short_fragment_rejects_vorrat_same_page(self):
        rows = blocks({1: '„Rat“\n\nBeleg Nr. 4: A'})
        result = rank(rows, [entry('x', 1, 'Der Vorrat reicht.')])[0]
        self.assertEqual(result['bucket'], 'review')
        self.assertTrue(result['short_direct'])

    def test_short_fragment_whole_word_same_page(self):
        rows = blocks({1: '„Rat“\n\nBeleg Nr. 4: A'})
        result = rank(rows, [entry('x', 1, 'Der RAT tagt.')])[0]
        self.assertEqual(result['bucket'], 'overlap')
        self.assertFalse(result['short_direct'])

    def test_short_fragment_whole_word_different_page(self):
        rows = blocks({1: '„Rat“\n\nBeleg Nr. 4: A'})
        result = rank(rows, [entry('x', 2, 'Der RAT tagt.')])[0]
        self.assertEqual(result['bucket'], 'review')
        self.assertTrue(result['short_direct'])

    def test_localize_or_fall_back(self):
        words = [('Falscher', 12, 30), ('Ein', 250, 278), ('Beispiel', 300, 324)]
        self.assertEqual(locate(words, 'Ein Beispiel'), (250, 324))
        self.assertIsNone(locate(words, 'Nicht vorhanden'))

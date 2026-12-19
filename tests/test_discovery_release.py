"""Check every public addition against the pre-discovery snapshot."""
import hashlib
import json
from pathlib import Path
import unittest

DATA = Path(__file__).resolve().parents[1] / 'data'


def load(name):
    return json.loads((DATA / (name + '.json')).read_text(encoding='utf8'))


class DiscoveryRelease(unittest.TestCase):
    def test_release(self):
        self.assertTrue((DATA / 'discovery_release.json').is_file())
        release = load('discovery_release')
        evidence = {e['id']: e for e in load('evidence')['entries']}
        anchors = {r['id']: r for r in load('ocr_candidates')['entries']}
        reviewed = release['reviewed_ranks']
        self.assertEqual(reviewed, [14, 15, 16, 17, 19, 20, 21, 22, 24, 25,
                                    26, 27, 28, 29, 30, 31, 32, 33, 36, 37] + list(range(41, 294)))
        self.assertEqual(release['outcomes'], dict(ready=199, outside=53, already_covered=12, hold=9))
        self.assertEqual(len(release['entries']), 202)
        self.assertEqual(len(release['new_anchors']), 95)
        self.assertEqual(len(set(release['new_anchors'])), 95)
        self.assertFalse({71, 75, 78, 86, 161, 210, 244, 255, 269} & {r['rank'] for r in release['entries']})
        self.assertEqual(sum(release['outcomes'].values()), len(reviewed))
        self.assertEqual(anchors['page-671-ref-347-03']['status'], 'citation_checked')
        self.assertEqual([r['rank'] for r in release['entries'] if r['rank'] > 280], [284, 284, 287])
        ranks, additions, links = set(), set(), set()
        for row in release['entries']:
            self.assertIn(row['rank'], reviewed)
            ranks.add(row['rank'])
            self.assertNotIn(row['entry_id'], additions)
            additions.add(row['entry_id'])
            e = evidence[row['entry_id']]
            self.assertTrue(e['sources'])
            self.assertTrue(all(s['verification'] == 'filing_only' for s in e['sources']))
            pairs = {(c['viewer_page'], c['beleg_number']) for c in e['filing_citations']}
            self.assertTrue(pairs or e.get('unnumbered_citations'))
            for key in row['candidate_ids']:
                anchor = anchors[key]
                self.assertEqual(anchor['status'], 'image_reviewed')
                self.assertIn((anchor['viewer_page'], anchor['beleg_number']), pairs)
                links.add(key)
        self.assertEqual(len(ranks), release['outcomes']['ready'])
        self.assertEqual(links - set(release['new_anchors']), links & set(list(anchors)[:950]))
        self.assertTrue(set(release['new_anchors']) <= links)
        for filename, removed, expected in (
                ('evidence', additions, 'fd5108de11be802669806713acbea0aabfbabb2518011d230d8349800d7374b5'),
                ('ocr_candidates', set(release['new_anchors']), '1604eb030c06c45e3b5a9f38cd61b25cfb4ad71a8c6702889b3f8be8cf4d1bf8')):
            payload = load(filename)
            payload['entries'] = [r for r in payload['entries'] if r['id'] not in removed]
            encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
            self.assertEqual(hashlib.sha256(encoded).hexdigest(), expected)

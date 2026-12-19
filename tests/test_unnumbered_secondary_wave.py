import copy
import json
from pathlib import Path
import sqlite3
import unittest

from scripts.build_database import populate

ROOT = Path(__file__).resolve().parents[1]


def data(path):
    return json.loads((ROOT / path).read_text())


class SecondaryWaveTests(unittest.TestCase):
    def test_six_bounded_filing_only_findings(self):
        wave = data('data/unnumbered_secondary_wave.json')
        entries = data('data/evidence.json')['entries']
        rows = wave['entries']
        self.assertEqual(len(entries), 1019)
        self.assertEqual(len(rows), 6)
        self.assertEqual(wave['holds'], [])
        self.assertEqual(len({r['entry_id'] for r in rows}), 6)
        self.assertEqual([r['viewer_page'] for r in rows], [120, 120, 190, 424, 603, 614])
        self.assertEqual([r['reference_kind'] for r in rows], ['expert_report'] * 4 + ['filing_screenshot'] * 2)
        self.assertEqual([e['id'] for e in entries[765:771]], [r['entry_id'] for r in rows])
        sources = set()
        for row, e in zip(rows, entries[765:771]):
            c = e['unnumbered_citations'][0]
            self.assertEqual((c['viewer_page'], c['reference_kind']), (row['viewer_page'], row['reference_kind']))
            self.assertIn(c['viewer_page'], e['page_refs'])
            self.assertEqual(e['filing_citations'], [])
            self.assertEqual(e['sources'][0]['verification'], 'filing_only')
            self.assertIsNone(e['sources'][0]['url'])
            self.assertNotIn(e['sources'][0]['id'], sources)
            sources.add(e['sources'][0]['id'])
            self.assertGreater(len(e['quote']), 50)
        self.assertEqual([e['actors'][0]['role'] for e in entries[765:771]],
                         ['speaker', 'speaker', 'attributed_author', 'attributed_author', 'attributed_author', 'publisher'])
        self.assertEqual(entries[769]['sources'][0]['published_on'], None)
        self.assertNotIn('WILLKOMMEN IN DER DDR 2.0!', entries[769]['quote'])
        self.assertEqual(entries[770]['actors'][0]['id'], 'afd-kreisverband-cloppenburg-vechta')
        self.assertNotIn('peter-borbe', [a['id'] for a in entries[770]['actors']])
        self.assertEqual(entries[770]['page_refs'], [614])
        self.assertEqual(data('data/ocr_triage_closeout.json')['current_public_inventory']['findings'], 1019)
        self.assertEqual(data('data/ocr_triage_closeout.json')['original_455']['concrete_blocked_cases'], 44)

    def test_enum_and_sql_constraint(self):
        kinds = data('data/evidence.schema.json')['$defs']['entry']['properties']['unnumbered_citations']['items']['properties']['reference_kind']['enum']
        self.assertEqual(kinds, ['parliamentary_record', 'parliamentary_document', 'party_program', 'expert_report', 'filing_screenshot'])
        entry = copy.deepcopy(data('data/evidence.json')['entries'][770])
        entry['unnumbered_citations'][0]['reference_kind'] = 'made_up'
        with sqlite3.connect(':memory:') as db, self.assertRaises(ValueError):
            populate(db, data('data/pages.json'), {'schema_version': 2, 'entries': [entry]})
        with sqlite3.connect(ROOT / 'data/afd.sqlite') as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence').fetchone()[0], 1019)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM unnumbered_citations').fetchone()[0], 122)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM ocr_candidates').fetchone()[0], 1032)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM page_single_read_sightings').fetchone()[0], 40)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE unnumbered_citations SET reference_kind='made_up' WHERE evidence_id=?",
                           (data('data/unnumbered_secondary_wave.json')['entries'][0]['entry_id'],))
            for row in data('data/unnumbered_secondary_wave.json')['entries']:
                eid = row['entry_id']
                self.assertEqual(db.execute('SELECT COUNT(*) FROM filing_citations WHERE evidence_id=?', (eid,)).fetchone()[0], 0)
                self.assertEqual(db.execute('SELECT reference_kind FROM unnumbered_citations WHERE evidence_id=?', (eid,)).fetchone()[0], row['reference_kind'])
                self.assertTrue(db.execute('SELECT 1 FROM unnumbered_citations WHERE evidence_id=? AND instr(lower(reference_text), ?) > 0',
                                           (eid, 'gutachten' if row['reference_kind']=='expert_report' else 'facebook')).fetchone())

    def test_site_search_and_correction_link(self):
        site = (ROOT / 'site.js').read_text()
        self.assertIn('FROM unnumbered_citations uc WHERE uc.evidence_id=e.id', site)
        self.assertIn('expert_report: \'Gutachten (Sekundärreferenz)\'', site)
        self.assertIn('filing_screenshot: \'Screenshot im Schriftsatz\'', site)
        self.assertIn('...(citations.length ? {belegnummer:', site)
        self.assertIn('unnumbered[0]?.viewer_page', site)

import json
from pathlib import Path
import tempfile
import unittest

from scripts.build_manifest import build, parse_bundle, EXPECTED_PAGES

ROOT = Path(__file__).resolve().parents[1]


class ManifestTests(unittest.TestCase):
    def test_committed_manifest_is_complete_and_well_formed(self):
        data = json.loads((ROOT / 'data/pages.json').read_text())
        self.assertEqual(len(data['pages']), EXPECTED_PAGES)
        self.assertEqual([x['page'] for x in data['pages']], list(range(1, EXPECTED_PAGES + 1)))
        for row in data['pages']:
            self.assertTrue(row['url'].endswith(f"/page-{row['page']:03d}.webp"))
            self.assertRegex(row['sha256'], r'^[0-9a-f]{64}$')

    def test_missing_and_duplicate_rejected(self):
        with self.assertRaises(ValueError):
            parse_bundle('url:`/__l5e/assets-v1/a/page-001.webp`')
        links = ''.join(f'url:`/__l5e/assets-v1/a/page-{i:03}.webp`' for i in range(1, 683))
        with self.assertRaises(ValueError):
            parse_bundle(links + 'url:`/__l5e/assets-v1/a/page-001.webp`')
        self.assertEqual(len(parse_bundle(links)), EXPECTED_PAGES)

    def test_invalid_image_rejected(self):
        links = ''.join(f'url:`/__l5e/assets-v1/a/page-{i:03}.webp`' for i in range(1, 683))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'bundle.js').write_text(links)
            (root / 'page-001.webp').write_bytes(b'not a webp')
            with self.assertRaises(ValueError):
                build(root / 'bundle.js', root)

    def test_small_pdf_assembly_and_ocr_combination(self):
        from PIL import Image
        from pypdf import PdfReader
        from scripts.download_report import assemble_pdf
        from scripts.ocr_report import combine
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            images = root / 'pages'
            images.mkdir()
            texts = root / 'text-pages'
            texts.mkdir()
            for n in (1, 2):
                Image.effect_noise((1191, 1684), 80).convert('RGB').save(images / f'page-{n:03}.webp', 'WEBP')
                (texts / f'page-{n:03}.txt').write_text(('Page 1 ' * 20) if n == 1 else ('Bildseite mit wenig Text. ' * 2))
            pdf = root / 'sample.pdf'
            assemble_pdf(images, pdf, numbers=[1, 2])
            self.assertEqual(len(PdfReader(pdf).pages), 2)
            combine(texts, root / 'ocr', count=2)
            full = (root / 'ocr/volltext.txt').read_text()
            self.assertIn('===== SEITE 001 / 2 =====', full)
            self.assertIn('===== SEITE 002 / 2 =====', full)
            self.assertIn('2\t', (root / 'ocr/qualitaet.tsv').read_text())
            self.assertIn('pruefen', (root / 'ocr/qualitaet.tsv').read_text())

    def test_evidence_has_no_false_reviewed_claims(self):
        data = json.loads((ROOT / 'data/evidence.json').read_text())
        self.assertEqual(data['schema_version'], 2)
        ids = [row['id'] for row in data['entries']]
        self.assertEqual(len(ids), len(set(ids)))
        for row in data['entries']:
            self.assertTrue(set(row['page_refs']) <= set(range(1, 683)))
            if row['verification_status'] == 'reviewed':
                self.assertTrue(row.get('reviewer'))
                self.assertTrue(row['quote'].strip())
                self.assertTrue(row['claim_in_filing'].strip())


if __name__ == '__main__':
    unittest.main()

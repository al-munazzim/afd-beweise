import hashlib
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SiteTests(unittest.TestCase):
    def test_result_section_precedes_document_pages(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertLess(html.index('<section aria-labelledby="entries-title">'),
                        html.index('<section aria-labelledby="pages-title">'))
        self.assertLess(html.index('id="timeline-section"'), html.index('id="entries"'))

    def test_result_pagination_and_actor_scope_are_explicit(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        js = (ROOT / 'site.js').read_text(encoding='utf-8')
        self.assertIn('id="entry-prev"', html)
        self.assertIn('id="entry-next"', html)
        self.assertIn('Akteur (nur bildgeprüfte Einträge)', html)
        self.assertIn('const entryBatch = 24;', js)
        self.assertIn('ORDER BY c.viewer_page, c.id LIMIT ? OFFSET ?', js)
        self.assertIn("c.status IN ('ocr_unverified','citation_checked','needs_adjudication')", js)
        self.assertIn('Prüfentscheidung vom ${candidate.reviewed_on}', js)
        self.assertIn('entryOffset = 0; renderEntries()', js)

    def test_site_script_url_is_content_versioned(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        match = re.search(r'<script src="site\.js\?v=([a-f0-9]{12})" defer>', html)
        self.assertIsNotNone(match, 'Unversioned JS can leave the timeline stuck loading in cached browsers')
        assert match is not None
        digest = hashlib.sha256((ROOT / 'site.js').read_bytes()).hexdigest()
        self.assertEqual(match.group(1), digest[:12])


    def test_database_urls_are_content_versioned(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        js = (ROOT / 'site.js').read_text(encoding='utf-8')
        digest = hashlib.sha256((ROOT / 'data/afd.sqlite').read_bytes()).hexdigest()[:12]
        self.assertIn(f"fetch('data/afd.sqlite?v={digest}')", js)
        self.assertIn(f'href="data/afd.sqlite?v={digest}"', html)


if __name__ == '__main__':
    unittest.main()

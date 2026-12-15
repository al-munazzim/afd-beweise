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

    def test_site_script_url_is_content_versioned(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        match = re.search(r'<script src="site\.js\?v=([a-f0-9]{12})" defer>', html)
        self.assertIsNotNone(match, 'Unversioned JS can leave the timeline stuck loading in cached browsers')
        assert match is not None
        digest = hashlib.sha256((ROOT / 'site.js').read_bytes()).hexdigest()
        self.assertEqual(match.group(1), digest[:12])


if __name__ == '__main__':
    unittest.main()

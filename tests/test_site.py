import hashlib
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SiteTests(unittest.TestCase):
    def test_image_discovery_stat_is_a_subset_of_evidence(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        js = (ROOT / 'site.js').read_text(encoding='utf-8')
        self.assertIn('id="stat-evidence-image-discovery"', html)
        self.assertIn('Davon aus dem Seitenbild-Pilotprojekt', html)
        self.assertIn("setStat('stat-evidence-image-discovery', query('SELECT COUNT(*) AS n FROM page_discovery_evidence')[0].n)", js)
        self.assertIn(r'(\d+[a-z*]?)', js)

    def test_context_precedes_search_and_links_to_reporting(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        banner = html.split('<aside id="context"', 1)[-1].split('</aside>', 1)[0]
        self.assertIn('id="context"', html)
        self.assertLess(html.index('id="context"'), html.index('id="search"'))
        self.assertIn('Klageerwiderung', banner)
        self.assertIn('nicht das ursprüngliche Gutachten', banner)
        self.assertIn('aria-controls="context"', html)
        self.assertIn('id="context-close"', banner)
        self.assertEqual(re.findall(r'href="https://(?:www\.)?([^/]+)/', banner),
                         ['nius.de', 'nius.de', 'tichyseinblick.de', 'apollo-news.net'])

    def test_result_section_precedes_document_pages(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertLess(html.index('<section aria-labelledby="entries-title">'),
                        html.index('<section aria-labelledby="pages-title">'))
        self.assertLess(html.index('id="timeline-section"'), html.index('id="entries"'))

    def test_search_explanations_are_optional(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('<details id="timeline-section">', html)
        details = html.split('<details id="timeline-section">')[1].split('</details>')[0]
        for field in ('database-summary', 'timeline-description', 'timeline'):
            self.assertIn(f'id="{field}"', details)
        self.assertIn('aria-describedby="date-help"', html)
        self.assertLess(html.index('id="date-help"'), html.index('id="to-year"'))
        self.assertNotIn('Suchtreffer:', (ROOT / 'site.js').read_text())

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

    def test_collapsible_page_to_anchor_statistics_precede_search(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        js = (ROOT / 'site.js').read_text(encoding='utf-8')
        self.assertLess(html.index('<details id="work-stats"'), html.index('<label for="search">'))
        self.assertIn('<details id="work-stats" class="work-stats">', html)
        self.assertIn('Was ist geprüft?', html)
        self.assertIn('Alle 293 Vorschläge', html)
        self.assertIn('keine Vollprüfung', html)
        self.assertNotIn('Ledger', html)
        self.assertIn('stat-search-total', html)
        self.assertIn('stat-search-total', js)
        for heading in ('Fundstellen (Zitate)', 'Automatisch erkannte Belegverweise', 'Dokumentseiten'):
            self.assertIn(heading, html)
        self.assertEqual(html.count('<details class="stat-help">'), 3)
        self.assertLess(html.index('id="work-stats"'), html.index('id="database-summary"'))
        self.assertLess(html.index('id="to-year"'), html.index('id="database-summary"'))
        self.assertIn('Aktuelle Suche: ${total.toLocaleString', js)
        self.assertIn('OCR-Statuszahlen widersprüchlich', js)
        self.assertIn('Seiteninventar widersprüchlich', js)
        for field in ('stat-pages-total', 'stat-pages-with-anchors', 'stat-pages-without-anchors',
                      'stat-pages-anchor-reviewed', 'stat-pages-with-evidence', 'stat-pages-complete',
                      'stat-anchors-total', 'stat-anchors-not-indexed', 'stat-anchors-indexed',
                      'stat-anchors-reviewed', 'stat-anchors-pending', 'stat-anchors-promoted',
                      'stat-anchors-citation', 'stat-anchors-open', 'stat-anchors-rejected',
                      'stat-evidence-total'):
            self.assertIn(f'id="{field}"', html)
            self.assertIn(f"setStat('{field}'", js)
        self.assertIn('SELECT COUNT(*) AS n FROM page_progress WHERE ocr_anchor_count > 0', js)
        self.assertIn('SELECT COUNT(DISTINCT page) AS n FROM evidence_pages', js)
        self.assertIn('SELECT COUNT(*) AS n FROM page_progress WHERE full_review_status', js)
        self.assertIn('SELECT COUNT(*) AS n FROM ocr_candidates', js)
        self.assertIn('counts.image_reviewed', js)
        self.assertNotIn('Auszug (nicht vollständiger Belegwortlaut)', js)
        self.assertIn('Zitat laut Schriftsatz', js)

    def test_page_discovery_statistic_is_nonadditive_and_not_a_release(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        js = (ROOT / 'site.js').read_text(encoding='utf-8')
        self.assertIn('Für die Belegsuche gesichtet', html)
        self.assertIn('id="stat-pages-discovery-sighted"', html)
        self.assertIn("setStat('stat-pages-discovery-sighted', qcSighted + singleSighted)", js)
        self.assertIn('FROM page_single_read_sightings', js)
        self.assertIn('id="stat-pages-discovery-qc"', html)
        self.assertIn('id="stat-pages-discovery-single"', html)
        self.assertIn('Eine Sichtung ist keine vollständige Seitenprüfung', html)
        self.assertIn('nicht addieren', html)
        self.assertIn('keine vollständige Seitenprüfung', html)
        self.assertIn('keine Zitatfreigabe', html)

    def test_umlaut_search_uses_explicit_sqlite_casefold(self):
        js = (ROOT / 'site.js').read_text(encoding='utf-8')
        self.assertIn("'Ü', 'ü'", js)
        self.assertIn("instr(${germanLower('e.quote')},?)", js)
        self.assertIn("instr(${germanLower('c.ocr_excerpt')},?)", js)

    def test_free_text_matches_exact_exhibit_numbers_in_both_result_types(self):
        js = (ROOT / 'site.js').read_text(encoding='utf-8')
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('FROM filing_citations fc WHERE fc.evidence_id=e.id AND fc.beleg_number=?', js)
        self.assertIn('c.beleg_number=?', js)
        self.assertIn('Belegnummer', html)

    def test_issue_report_links_keep_evidence_and_ocr_ids_distinct(self):
        js = (ROOT / 'site.js').read_text(encoding='utf-8')
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        form = (ROOT / '.github/ISSUE_TEMPLATE/fundstelle-korrigieren.yml').read_text(encoding='utf-8')
        self.assertIn("template: 'fundstelle-korrigieren.yml'", js)
        self.assertIn("'fundstelle-id': row.id", js)
        self.assertIn("'anker-id': candidate.id", js)
        self.assertIn("...(citations.length ? {belegnummer: [...new Set(citations.map(c => c.beleg_number))]", js)
        self.assertIn("'viewer-seite': candidate.viewer_page", js)
        self.assertIn('sourceLink(reportPage)', js)
        self.assertIn('sourceLink(page)', js)
        self.assertIn('Fehler zu diesem Eintrag melden (GitHub)', js)
        self.assertIn('GitHub-Konto erforderlich', html)
        for field in ('fundstelle-id', 'anker-id', 'belegnummer', 'viewer-seite', 'seitenbild', 'fehlerart', 'problem'):
            self.assertIn(f'id: {field}', form)
        self.assertIn('required: true', form)
        self.assertIn('labels: ["bug"]', form)

    def test_internal_page_viewer_uses_manifest_urls_and_bounded_neighbors(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        js = (ROOT / 'site.js').read_text(encoding='utf-8')
        for field in ('page-viewer', 'viewer-title', 'viewer-image', 'viewer-prev', 'viewer-next',
                      'viewer-close', 'viewer-zoom', 'viewer-source', 'viewer-status', 'viewer-scroll'):
            self.assertIn(f'id="{field}"', html)
        self.assertIn('<dialog id="page-viewer"', html)
        self.assertIn("query('SELECT source_url AS url FROM pages WHERE page=?', [pageNumber])", js)
        self.assertIn('const url = sourceLink(page);', js)
        self.assertIn('pageNumber < 1 || pageNumber > totalPages', js)
        self.assertIn('showViewerPage(viewerPage - 1)', js)
        self.assertIn('showViewerPage(viewerPage + 1)', js)
        self.assertIn('viewerButton(page.page, `Schriftsatz: Seite ${page.page}`)', js)
        self.assertIn('viewerButton(page.page, `Seitenbild ${page.page}', js)
        self.assertIn('viewerButton(row.page, `Seite ${row.page}', js)
        self.assertIn("$('page-viewer').showModal()", js)
        self.assertIn("$('viewer-source').href = url", js)
        self.assertIn('viewerZoom === 1 ? 1.5', js)
        self.assertNotIn('window.open(url', js)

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

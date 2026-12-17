#!/usr/bin/env python3
"""Read-only OCR-anchor availability and partitioned page-sighting progress."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path

if __package__:
    from .index_ocr_candidates import reviewed_ids, select
    from .next_full_coverage import select as select_full_coverage
else:
    from index_ocr_candidates import reviewed_ids, select
    from next_full_coverage import select as select_full_coverage

ROOT = Path(__file__).resolve().parents[1]
STATUSES = {'ocr_unverified', 'citation_checked', 'needs_adjudication', 'image_reviewed', 'rejected'}


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def unique(rows, key, label):
    values = [row[key] for row in rows]
    if len(set(values)) != len(values):
        raise ValueError(f'duplicate {label}')
    return set(values)


def availability(root, counts=(10, 100)):
    root = Path(root)
    raw_path = root / 'local/candidates.jsonl'
    # No absent private source can be interpreted as an empty exclusion list.
    raw = [json.loads(line) for line in raw_path.read_text(encoding='utf-8').splitlines()]
    manifest = load(root / 'data/pages.json')
    inventory = load(root / 'data/ocr_inventory.json')
    ledger = load(root / 'data/ocr_candidates.json')
    evidence = load(root / 'data/evidence.json')
    scans = load(root / 'data/page_scans.json')['scans']
    single = load(root / 'data/page_single_read_sightings.json')['sightings']
    reviews = load(root / 'data/page_reviews.json')
    completed = reviews['completed_pages']
    excluded = reviewed_ids(root / 'local/reviews', root / 'data/process_runs.json')
    raw_ids = unique(raw, 'id', 'raw candidate ID')
    raw_by_id = {row['id']: row for row in raw}
    if any(row['status'] != 'unreviewed_ocr_candidate' for row in raw):
        raise ValueError('invalid raw candidate status partition')
    indexed = unique(ledger['entries'], 'id', 'indexed candidate ID')
    if not indexed <= raw_ids:
        raise ValueError('indexed ID absent from raw OCR candidates')
    pages = {p['page']: p['sha256'] for p in manifest['pages']}
    inventory_pages = {p['page']: p for p in inventory['pages']}
    if len(pages) != len(manifest['pages']) or len(inventory_pages) != len(inventory['pages']) or pages.keys() != inventory_pages.keys():
        raise ValueError('duplicate or mismatched image manifest pages')
    raw_counts = Counter(r['viewer_page'] for r in raw)
    for page, digest in pages.items():
        item = inventory_pages[page]
        if item['image_sha256'] != digest or item['ocr_anchor_count'] != raw_counts[page]:
            raise ValueError('OCR inventory differs from raw candidates or image manifest')
    for row in raw:
        if pages.get(row['viewer_page']) != row['image_sha256']:
            raise ValueError('raw candidate image manifest mismatch')
    for row in ledger['entries']:
        if row['status'] not in STATUSES:
            raise ValueError('invalid indexed candidate status partition')
        if pages.get(row['viewer_page']) != row['image_sha256'] or inventory_pages[row['viewer_page']]['image_sha256'] != row['image_sha256']:
            raise ValueError('indexed candidate image manifest mismatch')
        source = raw_by_id[row['id']]
        if source['viewer_page'] != row['viewer_page'] or source['cited_beleg_number'] != row['beleg_number']:
            raise ValueError('indexed candidate differs from raw identity')
    scan_pages = unique(scans, 'page', 'page scan')
    single_pages = unique(single, 'page', 'single-read sighting')
    if scan_pages & single_pages:
        raise ValueError('overlapping page sighting lanes')
    sighted = scan_pages | single_pages
    full_pages = unique(completed, 'page', 'completed page')
    if any(p not in pages or pages[p] != row['image_sha256'] or row['status'] != 'image_sighted_for_anchor_discovery' for row in scans for p in [row['page']]):
        raise ValueError('page scan image manifest or status mismatch')
    if any(p not in pages or pages[p] != row['image_sha256'] or row['status'] != 'image_sighted_single_read' for row in single for p in [row['page']]):
        raise ValueError('single-read image manifest or status mismatch')
    if not full_pages <= pages.keys():
        raise ValueError('completed page outside image manifest')
    for row in completed:
        day = row.get('reviewed_on')
        try:
            valid_day = isinstance(day, str) and date.fromisoformat(day).isoformat() == day
        except ValueError:
            valid_day = False
        if (not isinstance(row.get('reviewer'), str) or not row['reviewer'].strip()
                or not valid_day or row.get('visual_scan_complete') is not True
                or not isinstance(row.get('anchor_ids'), list)
                or any(not isinstance(ident, str) for ident in row['anchor_ids'])):
            raise ValueError(f"page {row['page']} lacks verified closure fields")
    # Reuse the full-coverage selector's hash, exact-ID and duplicate-ID contract.
    raw_pages = {page: [] for page in pages}
    for row in raw:
        raw_pages[row['viewer_page']].append({'id': row['id']})
    queue = {'schema_version': 1, 'run_id': 'availability-check',
             'pages': [{'page': page, 'image_sha256': pages[page],
                        'anchors': raw_pages[page]} for page in sorted(pages)]}
    select_full_coverage(queue, reviews, 1)
    if any(row['viewer_page'] in full_pages and row['status'] in {'ocr_unverified', 'needs_adjudication'} for row in ledger['entries']):
        raise ValueError('completed page has open OCR status')
    reviewed_pairs = {(c['viewer_page'], c['beleg_number']) for e in evidence['entries'] for c in e['filing_citations']}
    unindexed = raw_ids - indexed
    local_ids = unindexed & excluded
    published_ids = {r['id'] for r in raw if r['id'] in unindexed and (r['viewer_page'], r['cited_beleg_number']) in reviewed_pairs}
    # Use the canonical selector, including its snippet gate, sorting and page/exhibit fallback.
    # Ask for the full raw pool, then retry with the selector's reported maximum.
    selected = []
    if raw:
        try:
            _, selected = select(raw, evidence, ledger, inventory, len(raw), 'availability-dry-run', excluded)
        except ValueError as exc:
            if not str(exc).startswith('Only '):
                raise
            eligible = int(str(exc).split()[1])
            if eligible:
                _, selected = select(raw, evidence, ledger, inventory, eligible, 'availability-dry-run', excluded)
    zero = {p for p in pages if inventory_pages[p]['ocr_anchor_count'] == 0}
    return {'ocr': {'raw_ids': len(raw_ids), 'indexed': len(indexed),
                    'raw_unindexed': len(unindexed), 'local_exclusions_raw_unindexed': len(local_ids),
                    'published_pair_exclusions_raw_unindexed': len(published_ids),
                    'exclusion_overlap_raw_unindexed': len(local_ids & published_ids),
                    'fresh_ids': [r['id'] for r in selected],
                    'deficits': {str(n): max(0, n - len(selected)) for n in counts}},
            'pages': {'total': len(pages), 'image_sighted': len(sighted),
                      'independently_qc_audited': len(scan_pages), 'single_read': len(single_pages),
                      'unsighted': len(pages.keys() - sighted),
                      'zero_ocr': len(zero), 'fully_completed': len(full_pages),
                      'sighted_zero_ocr': len(sighted & zero),
                      'sighted_with_ocr': len(sighted - zero),
                      'sighted_fully_completed': len(sighted & full_pages),
                      'zero_ocr_fully_completed': len(zero & full_pages)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--counts', type=int, nargs='+', default=[10, 100])
    args = parser.parse_args()
    if any(n < 1 for n in args.counts):
        parser.error('counts must be positive')
    try:
        print(json.dumps(availability(args.root, args.counts), ensure_ascii=False, sort_keys=True))
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as exc:
        parser.error(f'availability unavailable: {exc}')


if __name__ == '__main__':
    main()

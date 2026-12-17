#!/usr/bin/env python3
"""Index unverified OCR citation anchors without inventing actors, quotations or sources.

The tracked ID ledger makes repeated runs idempotent and prioritizes pages with no
indexed anchor. An OCR anchor is a navigation aid, not a verified allegation.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re


def citation_excerpt(row):
    text = row['ocr_context']
    number = re.escape(row['cited_beleg_number'])
    matches = list(re.finditer(r'Beleg\s*(?:Nr\.?|Nummer)\s*' + number + r'\b', text, re.I))
    if not matches:
        return None
    # extract_candidates clips 450 characters before the raw anchor (or at page
    # start). At the clip boundary the anchor is exactly at offset 450; near the
    # page start its ID ordinal identifies the match in the unclipped context.
    match = next((m for m in matches if m.start() == 450), None)
    if match is None:
        ordinal = re.search(r'-ref-[^-]+-(\d+)$', row.get('id', ''))
        anchors = list(re.finditer(r'\bBeleg\s*(?:Nr\.?|Nummer)\s*\d{1,4}\b', text, re.I))
        index = int(ordinal.group(1)) - 1 if ordinal else -1
        match = (next((m for m in matches if m.start() == anchors[index].start()), matches[-1])
                 if 0 <= index < len(anchors) else matches[-1])
    line_start = text.rfind('\n', 0, match.start()) + 1
    if (match.start() - line_start > 100
            or re.search(r'Beleg\s*(?:Nr\.?|Nummer)\s*\d{1,4}\b',
                         text[line_start:match.start()], re.I)):
        line_start = match.start()  # preserve this label, not a long prefix or earlier citation
    line_end = text.find('\n', match.end())
    if line_end == -1:
        line_end = len(text)
    next_anchor = re.search(r'\bBeleg\s*(?:Nr\.?|Nummer)\s*\d{1,4}\b',
                            text[match.end():line_end], re.I)
    snippet_end = min(match.end() + 210,
                      match.end() + next_anchor.start() if next_anchor else len(text))
    snippet = text[line_start:snippet_end].split('\n\n', 1)[0]
    snippet = re.sub(r'\s+', ' ', snippet).strip()
    if len(snippet) > 320:
        snippet = snippet[:318].rsplit(' ', 1)[0] + ' …'
    elif snippet and snippet[-1] not in '.!?…':
        snippet += ' …'  # OCR extraction contexts may end mid-line; never imply completeness
    return snippet if len(snippet) >= 20 else None


def reviewed_ids(reviews, process_runs=None):
    """Exclude exact anchors from decisions, drafts, reservations and recorded runs.

    A reserved worklist counts even if its decisions were never written. Legacy
    batch worklists store raw candidate rows under ``id``; unrelated page/quote
    worklists do not contain OCR candidate IDs and must not exclude whole pages.
    """
    if not reviews.is_dir():
        raise ValueError(f'Local reviews directory not found: {reviews}')
    excluded = set()
    for pattern in ('*.decisions.json', 'batch-*.review.json', '*.worklist.json'):
        for path in reviews.glob(pattern):
            data = json.loads(path.read_text())
            if path.name.startswith('no-quote-anchor-recheck-') and pattern == '*.worklist.json':
                if (not isinstance(data, dict) or data.get('schema_version') != 1
                        or not str(data.get('purpose', '')).startswith('private no-public-quote OCR anchor image recheck')
                        or not isinstance(data.get('parts'), list) or not data['parts']
                        or data.get('total_parts') != len(data['parts'])):
                    raise ValueError(f'Invalid OCR recheck worklist: {path}')
                parts = data['parts']
                if any(not isinstance(part, dict) or part.get('part') != index
                       or isinstance(part.get('part'), bool)
                       or not isinstance(part.get('entries'), list) or not part['entries']
                       for index, part in enumerate(parts, 1)):
                    raise ValueError(f'Invalid OCR recheck parts: {path}')
                rows = [row for part in parts for row in part['entries']]
                if data.get('total_anchors') != len(rows):
                    raise ValueError(f'Invalid OCR recheck count: {path}')
                ids = [row.get('id') if isinstance(row, dict) else None for row in rows]
                if any(not isinstance(ident, str) or not re.fullmatch(r'page-\d+-ref-\d+-\d+', ident)
                       for ident in ids) or len(set(ids)) != len(ids):
                    raise ValueError(f'Invalid OCR recheck IDs: {path}')
                excluded.update(ids)
                continue
            rows = data if isinstance(data, list) else data['entries']
            for row in rows:
                candidate_id = row.get('candidate_id')
                if candidate_id is None and path.name.startswith('batch-'):
                    candidate_id = row.get('id')
                if candidate_id is None:
                    if path.name.startswith('ocr-batch-') or pattern != '*.worklist.json':
                        raise ValueError(f'Missing candidate ID in {path}')
                    continue  # non-OCR page and quotation worklists
                excluded.add(candidate_id)
    if process_runs is not None:
        for run in json.loads(process_runs.read_text())['runs']:
            excluded.update(row['candidate_id'] for row in run.get('decisions', []))
    return excluded


def select(candidates, published, existing, inventory, count, batch_id, excluded_ids=()):
    if count < 1:
        raise ValueError('count must be positive')
    pages = {p['page']: p for p in inventory['pages']}
    selected_ids = {row['id'] for row in existing['entries']}
    selected_pages = Counter(row['viewer_page'] for row in existing['entries'])
    reviewed_refs = {(cite['viewer_page'], cite['beleg_number']) for e in published['entries']
                     for cite in e['filing_citations']}
    available = []
    for row in candidates:
        page = row['viewer_page']
        if row['id'] in selected_ids or row['id'] in excluded_ids or (page, row['cited_beleg_number']) in reviewed_refs:
            continue
        if page not in pages or row['image_sha256'] != pages[page]['image_sha256']:
            raise ValueError(f'Candidate image identity mismatch on page {page}')
        snippet = citation_excerpt(row)
        if not snippet:
            continue
        available.append((selected_pages[page] > 0, page, row['id'], row, snippet))
    available.sort(key=lambda t: (t[0], t[1], t[2]))
    new = []
    newly_used_pages = set()
    used_beleg_numbers = set()
    for _, page, _, row, snippet in available:
        if page in newly_used_pages or row['cited_beleg_number'] in used_beleg_numbers:
            continue  # prefer both distinct pages and distinct cited exhibit numbers
        new.append({'id': row['id'], 'viewer_page': page,
                    'beleg_number': row['cited_beleg_number'],
                    'image_sha256': row['image_sha256'],
                    'ocr_excerpt': snippet, 'status': 'ocr_unverified',
                    'batch_id': batch_id})
        newly_used_pages.add(page)
        used_beleg_numbers.add(row['cited_beleg_number'])
        if len(new) == count:
            break
    # A large batch can exhaust distinct eligible pages. First reuse pages
    # with a different exhibit number; only then repeat exhibit numbers.
    if len(new) < count:
        used_ids = {row['id'] for row in new}
        for _, page, _, row, snippet in available:
            if row['id'] in used_ids or row['cited_beleg_number'] in used_beleg_numbers:
                continue
            new.append({'id': row['id'], 'viewer_page': page,
                        'beleg_number': row['cited_beleg_number'],
                        'image_sha256': row['image_sha256'],
                        'ocr_excerpt': snippet, 'status': 'ocr_unverified',
                        'batch_id': batch_id})
            used_ids.add(row['id'])
            used_beleg_numbers.add(row['cited_beleg_number'])
            if len(new) == count:
                break
    if len(new) < count:
        used_ids = {row['id'] for row in new}
        for _, page, _, row, snippet in available:
            if row['id'] in used_ids:
                continue
            new.append({'id': row['id'], 'viewer_page': page,
                        'beleg_number': row['cited_beleg_number'],
                        'image_sha256': row['image_sha256'],
                        'ocr_excerpt': snippet, 'status': 'ocr_unverified',
                        'batch_id': batch_id})
            if len(new) == count:
                break
    if len(new) != count:
        raise ValueError(f'Only {len(new)} eligible new anchors for requested {count}')
    return {'schema_version': 1, 'entries': existing['entries'] + new}, new


def inventory_from_candidates(manifest, candidates):
    counts = Counter(row['viewer_page'] for row in candidates)
    pages = manifest['pages']
    if len(pages) != 682 or any(p['page'] != i for i, p in enumerate(pages, 1)):
        raise ValueError('Manifest must cover 682 ordered pages')
    return {'schema_version': 1, 'pages': [{'page': p['page'], 'image_sha256': p['sha256'],
                                            'ocr_anchor_count': counts[p['page']]} for p in pages]}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--candidates', type=Path, default=Path('local/candidates.jsonl'))
    ap.add_argument('--manifest', type=Path, default=Path('data/pages.json'))
    ap.add_argument('--evidence', type=Path, default=Path('data/evidence.json'))
    ap.add_argument('--output', type=Path, default=Path('data/ocr_candidates.json'))
    ap.add_argument('--inventory', type=Path, default=Path('data/ocr_inventory.json'))
    ap.add_argument('--count', type=int, default=50)
    ap.add_argument('--batch-id', default='ocr-pilot-001')
    ap.add_argument('--exclude-local-reviews', type=Path, default=None,
                    help='Optional local/reviews directory: skip exact drafted/decided IDs while indexing')
    args = ap.parse_args()
    if not args.output.resolve().is_relative_to((Path.cwd() / 'data').resolve()):
        ap.error('Output must be a tracked data/ file so work cannot be forgotten')
    rows = [json.loads(line) for line in args.candidates.read_text().splitlines()]
    manifest = json.loads(args.manifest.read_text())
    published = json.loads(args.evidence.read_text())
    inventory = inventory_from_candidates(manifest, rows)
    if args.inventory.is_file():
        if json.loads(args.inventory.read_text()) != inventory:
            raise ValueError('OCR inventory differs from tracked baseline; do not silently replace it')
    existing = json.loads(args.output.read_text()) if args.output.is_file() else {'schema_version': 1, 'entries': []}
    if existing['schema_version'] != 1 or len({r['id'] for r in existing['entries']}) != len(existing['entries']):
        raise ValueError('Invalid existing candidate ledger')
    if any(r['batch_id'] == args.batch_id for r in existing['entries']):
        raise ValueError(f'Batch id {args.batch_id} already exists; choose an explicit new id for another batch')
    excluded = reviewed_ids(args.exclude_local_reviews, Path('data/process_runs.json')) if args.exclude_local_reviews else set()
    selected, new = select(rows, published, existing, inventory, args.count, args.batch_id, excluded)
    args.inventory.write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + '\n')
    args.output.write_text(json.dumps(selected, ensure_ascii=False, indent=2) + '\n')
    print(f'Indexed {len(new)} OCR-unverified anchors on {len({r["viewer_page"] for r in new})} pages; '
          f'{len(selected["entries"])} total in tracked ledger; '
          f'inventory={sum(p["ocr_anchor_count"] for p in inventory["pages"])} anchors; '
          f'excluded_local_review_ids={len(excluded)}. '
          f'No page images or primary sources checked.')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Freeze an offline, quote-free page/anchor queue. Planning is not visual review."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGES = Path('/home/ubuntu/downloads/afd-gutachten-2026/pages')
OCR = Path('/home/ubuntu/downloads/afd-gutachten-2026/ocr/pages')


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def unique(rows, key, label):
    values = [row[key] for row in rows]
    if len(set(values)) != len(values):
        raise ValueError(f'duplicate {label}')
    return {row[key]: row for row in rows}


def plan(manifest, inventory, candidates, ledger, page_reviews, evidence, reviews, images, ocr):
    pages = manifest['pages']
    numbers = [p['page'] for p in pages]
    if not numbers or numbers != list(range(1, len(pages) + 1)):
        raise ValueError('manifest pages must be ordered and contiguous from 1')
    indexed = unique(inventory['pages'], 'page', 'inventory page')
    if len(indexed) != len(pages):
        raise ValueError('inventory page count mismatch')
    by_page = defaultdict(list)
    ids = unique(candidates, 'id', 'candidate ID')
    ledger_ids = unique(ledger['entries'], 'id', 'ledger ID')
    completed = unique(page_reviews['completed_pages'], 'page', 'completed page')
    refs = {(cite['viewer_page'], str(cite['beleg_number']))
            for entry in evidence['entries'] for cite in entry['filing_citations']}
    decisions = {}
    if not reviews.is_dir():
        raise ValueError(f'missing reviews directory: {reviews}')
    for path in sorted(reviews.glob('*.decisions.json')):
        for row in load(path)['entries']:
            cid = row['candidate_id']
            if cid in decisions and decisions[cid] != row['decision']:
                raise ValueError(f'conflicting decisions for {cid}')
            decisions[cid] = row['decision']
    for path in sorted(reviews.glob('batch-*.review.json')):
        for row in load(path):
            decisions.setdefault(row['candidate_id'], 'draft')
    if set(ledger_ids) - set(ids) or set(decisions) - set(ids):
        raise ValueError('ledger/review contains unknown anchor IDs')
    if set(completed) - set(numbers):
        raise ValueError('completed page outside manifest')
    for row in candidates:
        page = row['viewer_page']
        if page not in indexed or row['image_sha256'] != indexed[page]['image_sha256']:
            raise ValueError(f'candidate image mismatch: {row["id"]}')
        by_page[page].append(row)
    result = []
    for p in pages:
        number = p['page']
        digest = p['sha256']
        inv = indexed[number]
        if inv['image_sha256'] != digest or inv['ocr_anchor_count'] != len(by_page[number]):
            raise ValueError(f'inventory mismatch page {number}')
        image = images / f'page-{number:03}.webp'
        text = ocr / f'page-{number:03}.txt'
        if not image.is_file() or hashlib.sha256(image.read_bytes()).hexdigest() != digest:
            raise ValueError(f'missing/changed image page {number}')
        if not text.is_file():
            raise ValueError(f'missing OCR page {number}')
        # OCR text is checked against the exact extraction, not just file existence.
        if __package__:
            from scripts.extract_candidates import candidates_for_page
        else:
            from extract_candidates import candidates_for_page
        extracted = list(candidates_for_page(number, text.read_text(encoding='utf-8'), p))
        if [(r['id'], r['cited_beleg_number']) for r in extracted] != [
                (r['id'], r['cited_beleg_number']) for r in by_page[number]]:
            raise ValueError(f'OCR text/candidate mismatch page {number}')
        if number in completed and by_page[number]:
            missing = [r['id'] for r in by_page[number] if r['id'] not in decisions]
            if missing:
                raise ValueError(f'completed page {number} has undecided anchors: {missing}')
        anchors = []
        for row in by_page[number]:
            cid = row['id']
            published = ledger_ids.get(cid)
            if published and (published['viewer_page'] != number or
                              published['image_sha256'] != digest or
                              str(published['beleg_number']) != str(row['cited_beleg_number'])):
                raise ValueError(f'ledger identity mismatch: {cid}')
            anchors.append({'id': cid, 'beleg_number': row['cited_beleg_number'],
                            'ledger_status': published['status'] if published else None,
                            'local_decision': decisions.get(cid),
                            'duplicate_link_review': (number, str(row['cited_beleg_number'])) in refs})
        result.append({'page': number, 'image_sha256': digest, 'anchors': anchors,
                       'visual_scan_required': number not in completed,
                       'page_complete': number in completed})
    return {'schema_version': 1, 'source_sha256': {
        'manifest': hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest(),
        'inventory': hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest(),
        'candidates': hashlib.sha256(json.dumps(candidates, sort_keys=True).encode()).hexdigest()},
        'pages': result,
        'coverage': {'pages': len(result), 'anchors': len(ids),
                     'zero_ocr_pages': sum(not p['anchors'] for p in result),
                     'completed_pages': len(completed)}}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--manifest', type=Path, default=ROOT/'data/pages.json')
    ap.add_argument('--inventory', type=Path, default=ROOT/'data/ocr_inventory.json')
    ap.add_argument('--candidates', type=Path, default=ROOT/'local/candidates.jsonl')
    ap.add_argument('--ledger', type=Path, default=ROOT/'data/ocr_candidates.json')
    ap.add_argument('--page-reviews', type=Path, default=ROOT/'data/page_reviews.json')
    ap.add_argument('--evidence', type=Path, default=ROOT/'data/evidence.json')
    ap.add_argument('--reviews', type=Path, default=ROOT/'local/reviews')
    ap.add_argument('--images', type=Path, default=IMAGES)
    ap.add_argument('--ocr', type=Path, default=OCR)
    ap.add_argument('--run-id', required=True)
    ap.add_argument('--output', type=Path, default=ROOT/'local/reviews/full-coverage.queue.json')
    args = ap.parse_args()
    if not args.run_id.strip() or '/' in args.run_id or '\\' in args.run_id:
        ap.error('run-id must be nonempty and contain no path separator')
    if not args.output.resolve().is_relative_to((ROOT/'local').resolve()):
        ap.error('queue must remain under local/')
    rows = [json.loads(line) for line in args.candidates.read_text(encoding='utf-8').splitlines()]
    queue = plan(load(args.manifest), load(args.inventory), rows, load(args.ledger),
                 load(args.page_reviews), load(args.evidence), args.reviews, args.images, args.ocr)
    queue['run_id'] = args.run_id
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(queue, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(queue['coverage'], sort_keys=True))


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Select a disjoint, image-identity-checked review worklist from tracked OCR anchors.

This never re-indexes OCR or marks a page fully reviewed. If fewer than count
unreviewed published anchors remain, index a fresh OCR batch first.
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def select(ledger, manifest, inventory, excluded, count, images, ocr):
    pages = {p['page']: p for p in manifest['pages']}
    inventory_pages = {p['page']: p for p in inventory['pages']}
    selected = []
    seen = set()
    for row in ledger['entries']:
        candidate_id = row['id']
        if candidate_id in seen:
            raise ValueError(f'duplicate public candidate id: {candidate_id}')
        seen.add(candidate_id)
        if candidate_id in excluded or row['status'] != 'ocr_unverified':
            continue
        page = row['viewer_page']
        digest = row['image_sha256']
        if digest != pages[page]['sha256'] or digest != inventory_pages[page]['image_sha256']:
            raise ValueError(f'image manifest mismatch: {candidate_id}')
        image = images / f'page-{page:03}.webp'
        text = ocr / f'page-{page:03}.txt'
        if not image.is_file() or hashlib.sha256(image.read_bytes()).hexdigest() != digest or not text.is_file():
            raise ValueError(f'missing/mismatched local image or OCR text: {candidate_id}')
        selected.append({'candidate_id': candidate_id, 'viewer_page': page,
                         'beleg_number': row['beleg_number'], 'ocr_excerpt': row['ocr_excerpt'],
                         'image_path': str(image), 'ocr_path': str(text), 'image_sha256': digest})
        if len(selected) == count:
            break
    if len(selected) != count:
        raise ValueError(f'Only {len(selected)} eligible anchors; need {count}. Index a new tracked OCR batch first.')
    return selected


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--batch-id', required=True)
    ap.add_argument('--count', type=int, default=30)
    ap.add_argument('--part-size', type=int, default=10)
    ap.add_argument('--images', type=Path, default=Path('/home/ubuntu/downloads/afd-gutachten-2026/pages'))
    ap.add_argument('--ocr', type=Path, default=Path('/home/ubuntu/downloads/afd-gutachten-2026/ocr/pages'))
    ap.add_argument('--reviews', type=Path, default=ROOT/'local/reviews')
    args = ap.parse_args()
    if args.count < 1 or args.part_size < 1 or args.count % args.part_size:
        ap.error('count and part-size must be positive; count must be divisible by part-size')
    if not args.batch_id.startswith('ocr-batch-') or not args.batch_id.replace('-', '').isalnum():
        ap.error('use a simple ocr-batch-NNN identifier')
    outputs = [args.reviews/f'{args.batch_id}.worklist.json'] + [args.reviews/f'{args.batch_id}.part-{i}.worklist.json' for i in range(1, args.count//args.part_size+1)]
    if any(p.exists() for p in outputs):
        ap.error('worklist already exists; choose a fresh batch ID (never overwrite previous work)')
    excluded = set()
    for p in args.reviews.glob('*.decisions.json'):
        excluded.update(row['candidate_id'] for row in json.loads(p.read_text())['entries'])
    for p in args.reviews.glob('batch-*.review.json'):
        excluded.update(row['candidate_id'] for row in json.loads(p.read_text()))
    runs = json.loads((ROOT/'data/process_runs.json').read_text())
    for run in runs['runs']:
        excluded.update(row['candidate_id'] for row in run.get('decisions', []))
    selected = select(json.loads((ROOT/'data/ocr_candidates.json').read_text()),
                      json.loads((ROOT/'data/pages.json').read_text()),
                      json.loads((ROOT/'data/ocr_inventory.json').read_text()),
                      excluded, args.count, args.images, args.ocr)
    common = {'schema_version': 1, 'required_decision_schema_version': 2, 'batch_id': args.batch_id,
              'selection_rule': 'First eligible, published ocr_unverified anchors in ledger order; exclude all prior individual decisions and exact candidate IDs in local review drafts; image hashes matched to public manifest and inventory.'}
    for p, rows in zip(outputs, [selected] + [selected[i:i+args.part_size] for i in range(0, args.count, args.part_size)]):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({**common, 'entries': rows}, ensure_ascii=False, indent=2)+'\n')
    print(f'{args.batch_id}: selected {len(selected)} distinct IDs; excluded {len(excluded)} previously decided/drafted IDs; pages {selected[0]["viewer_page"]}–{selected[-1]["viewer_page"]}')
    print('\n'.join(p.name for p in outputs))


if __name__ == '__main__':
    main()

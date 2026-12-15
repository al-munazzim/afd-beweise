#!/usr/bin/env python3
"""Deterministically assign *unreviewed* OCR citation anchors to disjoint page batches.

This produces local worklists, never public evidence. OCR ranks pages for inspection,
not for attribution or publication. Reviewers must check the actual page image.
"""
import argparse
import json
from pathlib import Path
import re


def prepare(candidates, published, batch_count=10, options_per_batch=20):
    used_pages = {page for entry in published['entries'] for page in entry['page_refs']}
    by_page = {}
    for row in candidates:
        page = row['viewer_page']
        if page in used_pages:
            continue
        context = row['ocr_context']
        # A nearby citation line and a quote make the page more useful to inspect.
        score = sum(bool(re.search(pattern, context, re.I)) for pattern in
                    (r'(?:Materialsammlung|Belegkonvolut)\s+\d\d\.\d\d\.\d{4}',
                     r'Beleg\s+Nr\.', r'abgerufen', r'(?:vom|veröffentlicht)', r'[„“]'))
        if score < 4:
            continue
        previous = by_page.get(page)
        if previous is None or (score, -len(context), row['id']) > (previous[0], -len(previous[1]['ocr_context']), previous[1]['id']):
            by_page[page] = (score, row)
    pages = sorted(by_page)
    if not pages or len(pages) < batch_count * options_per_batch:
        raise ValueError(f'Only {len(pages)} eligible distinct pages; need {batch_count * options_per_batch}')
    batches = []
    for i in range(batch_count):
        lo = pages[0] + (pages[-1] - pages[0] + 1) * i // batch_count
        hi = pages[0] + (pages[-1] - pages[0] + 1) * (i + 1) // batch_count
        pool = [p for p in pages if lo <= p < hi]
        if len(pool) < options_per_batch:
            raise ValueError(f'Bucket {i + 1} has only {len(pool)} eligible pages')
        # Deterministic evenly spread picks, with the highest-scored anchor per page.
        picks = [pool[j * len(pool) // options_per_batch] for j in range(options_per_batch)]
        batches.append([by_page[p][1] for p in picks])
    assert len({r['viewer_page'] for batch in batches for r in batch}) == batch_count * options_per_batch
    return batches


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--candidates', type=Path, default=Path('local/candidates.jsonl'))
    ap.add_argument('--published', type=Path, default=Path('data/evidence.json'))
    ap.add_argument('--output-dir', type=Path, default=Path('local/reviews'))
    args = ap.parse_args()
    if not args.output_dir.resolve().is_relative_to((Path.cwd() / 'local').resolve()):
        ap.error('Worklists must stay under gitignored local/')
    candidates = [json.loads(line) for line in args.candidates.read_text().splitlines()]
    published = json.loads(args.published.read_text())
    batches = prepare(candidates, published)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for i, batch in enumerate(batches, 1):
        path = args.output_dir / f'batch-{i:02}.worklist.json'
        path.write_text(json.dumps(batch, ensure_ascii=False, indent=2) + '\n')
        print(f'{path}: {len(batch)} candidates on pages {batch[0]["viewer_page"]}–{batch[-1]["viewer_page"]}')


if __name__ == '__main__':
    main()

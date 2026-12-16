#!/usr/bin/env python3
"""Select bounded page work from a frozen queue; selection is NEVER a visual review.

Use a new --output for each batch. Reusing the same output replays that batch,
including after an interruption; completion is exclusively a separate reviewed
page record. No OCR excerpt or draft quote is copied into work batches.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def digest(queue):
    return hashlib.sha256(json.dumps(queue, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def select(queue, reviews, count):
    if not isinstance(count, int) or count < 1:
        raise ValueError('count-pages must be positive')
    if queue.get('schema_version') != 1 or not queue.get('run_id'):
        raise ValueError('invalid queue version or run ID')
    pages = queue['pages']
    if [p['page'] for p in pages] != list(range(1, len(pages) + 1)):
        raise ValueError('queue pages must be ordered and contiguous')
    all_ids = [a['id'] for p in pages for a in p['anchors']]
    if len(set(all_ids)) != len(all_ids):
        raise ValueError('duplicate anchor ID in queue')
    if reviews.get('schema_version') != 1:
        raise ValueError('invalid page review version')
    completed = {}
    for row in reviews['completed_pages']:
        number = row['page']
        if number in completed or number not in range(1, len(pages) + 1):
            raise ValueError('duplicate/out-of-range completed page')
        page = pages[number - 1]
        if (row.get('image_sha256') != page['image_sha256'] or
                not row.get('reviewer') or not row.get('reviewed_on') or
                not row.get('visual_scan_complete') or
                set(row.get('anchor_ids', [])) != {a['id'] for a in page['anchors']} or
                len(row['anchor_ids']) != len(page['anchors'])):
            raise ValueError(f'page {number} lacks verified closure fields; cannot skip')
        completed[number] = row
    chosen = [p for p in pages if p['page'] not in completed][:count]
    return {'schema_version': 1, 'queue_run_id': queue['run_id'],
            'queue_sha256': digest(queue), 'count_pages': count,
            'pages': [{'page': p['page'], 'image_sha256': p['image_sha256'],
                       'anchor_ids': [a['id'] for a in p['anchors']],
                       'visual_scan_required': True} for p in chosen],
            'remaining_incomplete_pages': len(pages) - len(completed),
            'completed_pages': len(completed)}


def write_batch(path, batch, queue):
    """Publish atomically without overwriting an earlier selection."""
    if batch['queue_sha256'] != digest(queue) or batch['queue_run_id'] != queue['run_id']:
        raise ValueError('batch does not match supplied queue')
    if path.exists():
        existing = json.loads(path.read_text(encoding='utf-8'))
        if (existing.get('schema_version'), existing.get('queue_run_id'),
                existing.get('queue_sha256'), existing.get('count_pages')) != (
                batch['schema_version'], batch['queue_run_id'],
                batch['queue_sha256'], batch['count_pages']):
            raise ValueError('existing batch belongs to another queue/count')
        # A digest alone does not authenticate the stored selection: verify
        # every stored ID/hash against the immutable source queue on replay.
        pages = existing.get('pages')
        source = {p['page']: p for p in queue['pages']}
        if (not isinstance(pages, list) or len(pages) > batch['count_pages']
                or any(not isinstance(p, dict) for p in pages)
                or any(not isinstance(p.get('page'), int) or isinstance(p['page'], bool)
                       for p in pages)
                or [p['page'] for p in pages] != sorted(set(p['page'] for p in pages))
                or any(set(p) != {'page', 'image_sha256', 'anchor_ids', 'visual_scan_required'}
                       or p['visual_scan_required'] is not True
                       or p['page'] not in source
                       or p['image_sha256'] != source[p['page']]['image_sha256']
                       or p['anchor_ids'] != [a['id'] for a in source[p['page']]['anchors']]
                       for p in pages)):
            raise ValueError('existing batch has invalid page selection')
        # An interrupted batch must retain its original pages, not silently
        # acquire new ones because review records changed since first selection.
        return existing, False
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='.full-coverage-', delete=False) as stream:
            name = stream.name
            json.dump(batch, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.link(name, path)  # exclusive creation; a concurrent batch cannot be overwritten
        return batch, True
    except FileExistsError:
        return write_batch(path, batch, queue)
    finally:
        if name is not None:
            Path(name).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--queue', type=Path, default=ROOT/'local/reviews/full-coverage.queue.json')
    parser.add_argument('--page-reviews', type=Path, default=ROOT/'data/page_reviews.json')
    parser.add_argument('--count-pages', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not args.output.resolve().is_relative_to((ROOT/'local').resolve()):
        parser.error('batch must remain under local/')
    queue = json.loads(args.queue.read_text(encoding='utf-8'))
    reviews = json.loads(args.page_reviews.read_text(encoding='utf-8'))
    batch, created = write_batch(args.output, select(queue, reviews, args.count_pages), queue)
    print(json.dumps({'created': created, 'queue_run_id': batch['queue_run_id'],
                      'selected_pages': [p['page'] for p in batch['pages']],
                      'completed_pages': batch['completed_pages'],
                      'remaining_incomplete_pages': batch['remaining_incomplete_pages']}))


if __name__ == '__main__':
    main()

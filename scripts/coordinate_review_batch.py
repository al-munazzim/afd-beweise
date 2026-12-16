#!/usr/bin/env python3
"""Durable private 100-anchor handoff. No workers are launched or evidence published.

prepare is exclusive and idempotent; status derives progress from files, not assertions.
A worker receives exactly one part worklist and may write only its part decisions;
an independent worker may write only its part QC after decisions are audited.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re

from scripts.select_review_worklist import ROOT, select


def load(path):
    return json.loads(path.read_text())


def dump_exclusive(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as out:
        json.dump(value, out, ensure_ascii=False, indent=2)
        out.write('\n')
        out.flush()
        os.fsync(out.fileno())


def checked_ids(rows, expected):
    ids = [row['candidate_id'] for row in rows]
    return len(ids) == expected and len(set(ids)) == expected


def prepare(root, reviews, images, ocr, batch_id, count=100, part_size=10):
    if not reviews.is_dir():
        raise ValueError(f'local review directory missing: {reviews}')
    with (reviews / '.coordinator.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _prepare(root, reviews, images, ocr, batch_id, count, part_size)


def _prepare(root, reviews, images, ocr, batch_id, count, part_size):
    if not re.fullmatch(r'ocr-batch-[a-zA-Z0-9-]+', batch_id):
        raise ValueError('invalid batch id')
    if count != 100 or part_size != 10:
        raise ValueError('this coordinator requires exactly ten parts of ten')
    target = reviews / f'{batch_id}.handoff'
    if target.exists():
        return status(target)
    # No old work may be silently overwritten or selected again, even if not yet decided.
    if any(reviews.glob(f'{batch_id}.*')):
        raise ValueError('batch id already in use')
    excluded = set()
    for pattern in ('*.decisions.json', 'batch-*.review.json', 'ocr-batch-*.worklist.json'):
        for path in reviews.glob(pattern):
            value = load(path)
            rows = value if isinstance(value, list) else value['entries']
            excluded.update(row['candidate_id'] for row in rows)
    for path in reviews.glob('*.handoff/worklist.json'):
        excluded.update(row['candidate_id'] for row in load(path)['entries'])
    for run in load(root / 'data/process_runs.json')['runs']:
        excluded.update(row['candidate_id'] for row in run.get('decisions', []))
    selected = select(load(root / 'data/ocr_candidates.json'), load(root / 'data/pages.json'),
                      load(root / 'data/ocr_inventory.json'), excluded, count, images, ocr)
    if not checked_ids(selected, count):
        raise ValueError('duplicate or missing selected IDs')
    # Exclusive directory reservation: a crash leaves inspectable state, never a new batch.
    target.mkdir(parents=True)
    common = {'schema_version': 1, 'required_decision_schema_version': 2, 'batch_id': batch_id}
    try:
        dump_exclusive(target / 'worklist.json', {**common, 'entries': selected})
        for n in range(10):
            dump_exclusive(target / f'part-{n+1}.worklist.json',
                           {**common, 'entries': selected[n*10:(n+1)*10]})
        dump_exclusive(target / 'state.json', {'batch_id': batch_id, 'schema_version': 1,
                                               'selected_ids': [r['candidate_id'] for r in selected],
                                               'phase': 'awaiting_review_workers',
                                               'publication': 'forbidden'})
    except Exception:
        # Preserve partial files for diagnosis; never reuse an incomplete reservation.
        raise
    return status(target)


def status(target):
    state = load(target / 'state.json')
    ids = state['selected_ids']
    if len(ids) != 100 or len(set(ids)) != 100:
        raise ValueError('invalid persisted selection')
    parts = []
    for n in range(1, 11):
        worklist = load(target / f'part-{n}.worklist.json')
        expected = ids[(n-1)*10:n*10]
        if [r['candidate_id'] for r in worklist['entries']] != expected:
            raise ValueError(f'part {n} selection corrupted')
        decisions = target / f'part-{n}.decisions.json'
        qc = target / f'part-{n}.qc.json'
        decision_valid = False
        qc_valid = False
        if decisions.exists():
            result = load(decisions)
            decision_valid = result.get('schema_version') == 2 and [r.get('candidate_id') for r in result.get('entries', [])] == expected
        if qc.exists():
            result = load(qc)
            qc_valid = (decision_valid and result.get('batch_id') == state['batch_id']
                        and result.get('part') == n and
                        [r.get('candidate_id') for r in result.get('entries', [])] == expected
                        and all(r.get('qc') in ('pass', 'adjust', 'hold') for r in result['entries']))
        parts.append({'part': n, 'decision_ids_ordered': decision_valid, 'qc_ids_ordered': qc_valid,
                      'needs_review': not decisions.exists(),
                      'needs_audit': decisions.exists() and not decision_valid,
                      'needs_independent_qc': decision_valid and not qc.exists(),
                      'needs_qc_check': qc.exists() and not qc_valid})
    return {'batch_id': state['batch_id'], 'selected': len(ids), 'reviewed_parts': sum(p['decision_ids_ordered'] for p in parts),
            'qc_recorded_parts': sum(p['qc_ids_ordered'] for p in parts),
            'parts': parts, 'publication': 'forbidden',
            'note': 'Order checks only; image review, schema-v2 audit and independent image QC must be verified separately.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'status'))
    parser.add_argument('--batch-id', required=True)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--reviews', type=Path, default=None)
    parser.add_argument('--images', type=Path, default=Path('/home/ubuntu/downloads/afd-gutachten-2026/pages'))
    parser.add_argument('--ocr', type=Path, default=Path('/home/ubuntu/downloads/afd-gutachten-2026/ocr/pages'))
    args = parser.parse_args()
    reviews = args.reviews or args.root / 'local/reviews'
    result = (prepare(args.root, reviews, args.images, args.ocr, args.batch_id) if args.action == 'prepare'
              else status(reviews / f'{args.batch_id}.handoff'))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

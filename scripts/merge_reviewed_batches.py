#!/usr/bin/env python3
"""Merge explicitly approved image-review drafts into a local schema-v2 preview.

This never publishes automatically. Only the coordinator writes the approval file after
substantive image/citation review and independently runs the DB build and tests.
"""
import argparse
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Two identical quotations in the filing, each cited on two distinct viewer pages.
SAME_QUOTE = {'filing-p267-b195': 'filing-p058-b2',
              'filing-p227-b139': 'filing-p068-b139'}
CANONICAL_ACTORS = {
    'afd-fraktion-bundestag': ('AfD-Fraktion im Deutschen Bundestag', 'AfD-Fraktion Bundestag'),
    'afd-stadtverband-bitterfeld-wolfen': ('AfD-Stadtverband Bitterfeld-Wolfen (ST)', 'AfD-Stadtverband Bitterfeld-Wolfen'),
}
# Different remarks in the same AfD TV video; one source, two evidence entries.
SAME_SOURCE = {'filing-p102-b109', 'filing-p249-b162'}


def merge(existing, records, approved_ids):
    by_id = {}
    for r in records:
        eid = r['entry']['id']
        if eid in by_id: raise ValueError(f'Duplicate draft id: {eid}')
        by_id[eid] = r
    unknown = approved_ids - by_id.keys()
    if unknown: raise ValueError(f'Approval ids without a review record: {sorted(unknown)}')
    selected = [copy.deepcopy(by_id[eid]['entry']) for eid in sorted(approved_ids)]
    selected_by_id = {e['id']: e for e in selected}
    for actor_id, (name, alias) in CANONICAL_ACTORS.items():
        for entry in selected:
            for actor in entry['actors']:
                if actor['id'] == actor_id:
                    actor['name'] = name
                    actor['aliases'] = sorted(set(actor.get('aliases', [])) | {alias})
    if SAME_SOURCE <= selected_by_id.keys():
        video = selected_by_id['filing-p249-b162']['sources'][0]
        video['id'] = 'source-p102-b109'
        selected_by_id['filing-p102-b109']['sources'] = [copy.deepcopy(video)]
        for eid in SAME_SOURCE:
            selected_by_id[eid]['notes'] += ' Identische ursprüngliche Videoquelle wie die zweite Fundstelle; gemeinsame Quellen-ID.'
    for duplicate, canonical in SAME_QUOTE.items():
        if duplicate in selected_by_id:
            if canonical not in selected_by_id:
                raise ValueError(f'Cannot merge {duplicate} without {canonical}')
            target = selected_by_id[canonical]
            other = selected_by_id.pop(duplicate)
            if target['quote'] != other['quote']:
                raise ValueError(f'Expected the same quotation: {duplicate}')
            for field in ('page_refs', 'filing_citations'):
                target[field].extend(other[field])
            target['page_refs'].sort()
            target['notes'] += ' Dieselbe Quelle und derselbe Wortlaut sind zusätzlich auf der zweiten Viewer-Seite zitiert.'
    entries = existing['entries'] + sorted(selected_by_id.values(), key=lambda e:(e['page_refs'][0],e['id']))
    if len({e['id'] for e in entries}) != len(entries): raise ValueError('Public evidence ID collision')
    pages = [p for e in entries for p in e['page_refs']]
    if len(set(pages)) != len(pages): raise ValueError('Repeated page in multiple entries')
    sources = {s['id'] for e in selected_by_id.values() for s in e['sources']}
    return {'schema_version': 2, 'entries': entries}, len(selected_by_id), len(sources)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--review-dir', type=Path, default=ROOT/'local/reviews')
    ap.add_argument('--approved', type=Path, required=True)
    ap.add_argument('--output', type=Path, default=ROOT/'local/reviews/merged-approved.json')
    args = ap.parse_args()
    if not args.output.resolve().is_relative_to((ROOT/'local').resolve()):
        ap.error('Output must remain under gitignored local/; publication is a separate verified step')
    approvals = json.loads(args.approved.read_text())
    approved_ids = set(approvals['approved_entry_ids'])
    if len(approved_ids) != len(approvals['approved_entry_ids']): raise ValueError('Duplicate approval IDs')
    records = []
    for path in sorted(args.review_dir.glob('batch-*.review.json')):
        records.extend(json.loads(path.read_text()))
    existing = json.loads((ROOT/'data/evidence.json').read_text())
    merged, new_evidence, new_sources = merge(existing, records, approved_ids)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(merged, ensure_ascii=False, indent=2)+'\n')
    print(f'Local preview only: {new_evidence} new evidence entries, {new_sources} distinct new source ids; {len(merged["entries"])} total → {args.output}')


if __name__ == '__main__':
    main()

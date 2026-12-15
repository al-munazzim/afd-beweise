#!/usr/bin/env python3
"""Mechanical audit of image-review drafts. Never publishes or marks them approved."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_IMAGES = Path('/home/ubuntu/downloads/afd-gutachten-2026/pages')
DEFAULT_OCR = Path('/home/ubuntu/downloads/afd-gutachten-2026/ocr/pages')


def audit_batch(batch, worklist, reviews, manifest, validator, images, ocr):
    by_id = {r['id']: r for r in worklist}
    image_meta = {r['page']: r for r in manifest['pages']}
    existing_ids = set()
    results = []
    for i, record in enumerate(reviews):
        problems = []
        warnings = []
        candidate = by_id.get(record.get('candidate_id'))
        entry = record.get('entry', {})
        eid = entry.get('id', f'item-{i}')
        page_refs = entry.get('page_refs', [])
        page = candidate['viewer_page'] if candidate else None
        if candidate is None or record.get('candidate_id') in existing_ids:
            problems.append('unknown_or_duplicate_candidate_id')
        existing_ids.add(record.get('candidate_id'))
        if (not page_refs or page not in page_refs
            or sorted(page_refs) != list(range(min(page_refs), max(page_refs) + 1))):
            problems.append('viewer_page_mismatch')
        citations = entry.get('filing_citations', [])
        if not candidate or len(citations) != 1 or citations[0].get('beleg_number') != candidate['cited_beleg_number'] or citations[0].get('viewer_page') != page:
            problems.append('beleg_reference_mismatch')
        if record.get('image_quote_verified') is not True or record.get('image_citation_verified') is not True:
            problems.append('missing_image_check')
        schema_errors = list(validator.iter_errors(entry))
        if schema_errors:
            problems.extend('schema:' + '/'.join(str(p) for p in err.path) + ':' + err.message for err in schema_errors[:5])
        if candidate:
            expected_hash = image_meta[page]['sha256']
            image_path = images / f'page-{page:03}.webp'
            if record.get('image_sha256') != expected_hash or candidate['image_sha256'] != expected_hash:
                problems.append('hash_manifest_mismatch')
            if not image_path.is_file() or hashlib.sha256(image_path.read_bytes()).hexdigest() != expected_hash:
                problems.append('image_missing_or_corrupt')
            for referenced_page in page_refs:
                if referenced_page not in image_meta:
                    problems.append('unknown_referenced_page')
                    continue
                extra_path = images / f'page-{referenced_page:03}.webp'
                if not extra_path.is_file() or hashlib.sha256(extra_path.read_bytes()).hexdigest() != image_meta[referenced_page]['sha256']:
                    problems.append('referenced_image_missing_or_corrupt')
            text_path = ocr / f'page-{page:03}.txt'
            text = text_path.read_text() if text_path.is_file() else ''
            number = re.escape(candidate['cited_beleg_number'])
            match = re.search(r'Beleg\s*Nr\.?\s*' + number + r'\b', text, re.I)
            if not match:
                problems.append('beleg_not_found_in_ocr')
            else:
                context = text[max(0, match.start() - 150):match.end() + 500]
                for field in ('collection_date',):
                    value = citations[0].get(field) if citations else None
                    if value:
                        try:
                            found = date.fromisoformat(value).strftime('%d.%m.%Y') in context
                        except (TypeError, ValueError):
                            problems.append(field + '_invalid')
                        else:
                            if not found: warnings.append(field + '_not_in_citation_context')
                for source in entry.get('sources', []):
                    for field in ('published_on', 'accessed_on'):
                        value = source.get(field)
                        if value:
                            try:
                                found = date.fromisoformat(value).strftime('%d.%m.%Y') in context
                            except (TypeError, ValueError):
                                problems.append(field + '_invalid')
                            else:
                                if not found: warnings.append(field + '_not_in_citation_context')
            quote = re.sub(r'\s+', ' ', entry.get('quote', '')).strip()
            normalized_text = re.sub(r'\s+', ' ', text)
            if quote and quote not in normalized_text:
                warnings.append('quote_not_verbatim_in_ocr_recheck_image')
        for source in entry.get('sources', []):
            if source.get('verification') != 'filing_only':
                problems.append('primary_source_verification_unsubstantiated')
        if entry.get('verification_status') != 'reviewed':
            problems.append('unreviewed_public_entry')
        results.append({'batch': batch, 'candidate_id': record.get('candidate_id'), 'entry_id': eid,
                        'page': page, 'problems': sorted(set(problems)), 'warnings': sorted(set(warnings))})
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--review-dir', type=Path, default=ROOT / 'local/reviews')
    ap.add_argument('--images', type=Path, default=DEFAULT_IMAGES)
    ap.add_argument('--ocr', type=Path, default=DEFAULT_OCR)
    ap.add_argument('--output', type=Path, default=ROOT / 'local/reviews/audit-report.json')
    args = ap.parse_args()
    schema = json.loads((ROOT / 'data/evidence.schema.json').read_text())
    entry_schema = {'$schema': schema['$schema'], '$defs': schema['$defs'], '$ref': '#/$defs/entry'}
    validator = Draft202012Validator(entry_schema)
    manifest = json.loads((ROOT / 'data/pages.json').read_text())
    all_results = []
    for n in range(1, 11):
        batch = f'{n:02}'
        worklist_path = args.review_dir / f'batch-{batch}.worklist.json'
        review_path = args.review_dir / f'batch-{batch}.review.json'
        if not review_path.is_file():
            print('not ready', review_path)
            continue
        worklist = json.loads(worklist_path.read_text())
        reviews = json.loads(review_path.read_text())
        if not isinstance(reviews, list):
            raise ValueError(f'{review_path} must contain a JSON array')
        rows = audit_batch(batch, worklist, reviews, manifest, validator, args.images, args.ocr)
        all_results.extend(rows)
        print(batch, 'records', len(rows), 'problems', sum(bool(r['problems']) for r in rows),
              'OCR warnings', sum(bool(r['warnings']) for r in rows))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(all_results, ensure_ascii=False, indent=2) + '\n')
    print('audited', len(all_results), 'mechanical-only; report', args.output)


if __name__ == '__main__':
    main()

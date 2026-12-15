#!/usr/bin/env python3
"""Mechanical audit of individually timed image reviews; never approves content."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

from jsonschema import Draft202012Validator
from scripts.audit_review_batches import audit_batch

ROOT = Path(__file__).resolve().parents[1]
VALID = {'evidence_ready', 'citation_only', 'unclear', 'reject', 'needs_adjudication'}


def citation_near_page_start(text, beleg_number):
    """Conservative OCR hint: a leading citation may close a quote on the previous image."""
    match = re.search(r'Beleg\s+(?:Nr\.?|Nummer)\s*' + re.escape(str(beleg_number)) + r'\b', text, re.I)
    return match is None or match.start() <= len(text) / 4


def audit(worklist, result, public, manifest, validator, images, ocr, expected_count=10):
    expected = worklist['entries']
    records = result['entries']
    problems = []
    version = result.get('schema_version', 1)
    if version not in (1, 2):
        problems.append('unsupported_review_schema_version')
    if version != worklist.get('required_decision_schema_version', 1):
        problems.append('decision_schema_version_mismatch')
    if len(expected) != expected_count or len(records) != expected_count:
        problems.append(f'expected_exactly_{expected_count}')
    ids = [r.get('candidate_id') for r in records]
    if ids != [r['candidate_id'] for r in expected]:
        problems.append('missing_duplicate_or_reordered_ids')
    public_ids = {row['id']: row for row in public['entries']}
    image_meta = {row['page']: row for row in manifest['pages']}
    details = []
    for i, record in enumerate(records):
        errors = []
        item = expected[i] if i < len(expected) else None
        if not item or record.get('candidate_id') != item['candidate_id']:
            errors.append('worklist_mismatch')
        elif item['candidate_id'] not in public_ids:
            errors.append('not_in_published_candidate_ledger')
        elif ((record.get('decision') == 'evidence_ready' and public_ids[item['candidate_id']]['status'] not in {'ocr_unverified', 'image_reviewed'})
              or (record.get('decision') == 'citation_only' and public_ids[item['candidate_id']]['status'] not in {'ocr_unverified', 'citation_checked'})
              or (record.get('decision') == 'needs_adjudication' and public_ids[item['candidate_id']]['status'] not in {'ocr_unverified', 'needs_adjudication'})
              or (record.get('decision') in {'unclear', 'reject'} and public_ids[item['candidate_id']]['status'] not in {'ocr_unverified', 'rejected'})):
            errors.append('candidate_status_inconsistent_with_decision')
        if record.get('decision') not in VALID or not isinstance(record.get('reason'), str) or not record['reason'].strip():
            errors.append('invalid_or_unexplained_decision')
        for field in ('started_at_utc', 'ended_at_utc'):
            try:
                value = datetime.fromisoformat(record[field].replace('Z', '+00:00'))
                offset = value.utcoffset()
                if offset is None or offset.total_seconds() != 0:
                    raise ValueError('not UTC')
            except (KeyError, ValueError, AttributeError) as exc:
                errors.append(f'invalid_{field}:{exc}')
        try:
            elapsed = float(record['elapsed_seconds'])
            if elapsed < 0:
                raise ValueError('negative')
            start = datetime.fromisoformat(record['started_at_utc'].replace('Z', '+00:00'))
            end = datetime.fromisoformat(record['ended_at_utc'].replace('Z', '+00:00'))
            if end < start or abs((end-start).total_seconds()-elapsed) > 5:
                raise ValueError('elapsed does not match wall-clock interval')
        except (KeyError, ValueError, TypeError) as exc:
            errors.append(f'invalid_duration:{exc}')
        if item:
            page = item['viewer_page']
            if record.get('viewer_page') != page or record.get('beleg_number') != item['beleg_number']:
                errors.append('page_or_beleg_mismatch')
            path = images / f'page-{page:03}.webp'
            if (not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != item['image_sha256']
                or image_meta[page]['sha256'] != item['image_sha256']
                or record.get('image_sha256') != item['image_sha256']):
                errors.append('image_hash_mismatch')
        if record.get('decision') == 'evidence_ready':
            if record.get('image_quote_verified') is not True or record.get('image_citation_verified') is not True:
                errors.append('missing_image_check_flags')
            if record.get('entry') is None or list(validator.iter_errors(record['entry'])):
                errors.append('invalid_evidence_schema')
            if item and isinstance(record.get('entry'), dict):
                citations = record['entry'].get('filing_citations', [])
                if not any(c.get('viewer_page') == item['viewer_page'] and c.get('beleg_number') == item['beleg_number'] for c in citations):
                    errors.append('no_matching_citation')
                if record['entry'].get('date_basis') != 'attributed_in_filing' or any(s.get('verification') != 'filing_only' for s in record['entry'].get('sources', [])):
                    errors.append('unsubstantiated_primary_verification')
            if version == 2 and isinstance(record.get('entry'), dict):
                entry = record['entry']
                start = record.get('quote_start_page')
                end = record.get('quote_end_page')
                pages = record.get('quote_pages_checked')
                first = record.get('observed_quote_start')
                last = record.get('observed_quote_end')
                if (record.get('full_filing_quote_verified') is not True
                    or not isinstance(start, int) or isinstance(start, bool)
                    or not isinstance(end, int) or isinstance(end, bool)
                    or not isinstance(pages, list) or not isinstance(first, str) or not first.strip()
                    or not isinstance(last, str) or not last.strip()):
                    errors.append('missing_full_quote_boundary_check')
                else:
                    refs = entry.get('page_refs', [])
                    if (start < 1 or end > 682 or start > end or end > record.get('viewer_page', 0)
                        or pages != list(range(start, end + 1))
                        or not set(pages).issubset(refs)):
                        errors.append('quote_pages_incomplete')
                    quote = ' '.join(entry.get('quote', '').split())
                    if (not quote.startswith(' '.join(first.split()))
                        or not quote.endswith(' '.join(last.split()))):
                        errors.append('quote_boundary_mismatch')
                if item and item['viewer_page'] > 1:
                    text_path = ocr / f'page-{item["viewer_page"]:03}.txt'
                    text = text_path.read_text() if text_path.is_file() else ''
                    if citation_near_page_start(text, item['beleg_number']):
                        previous = item['viewer_page'] - 1
                        inspected = record.get('neighbor_pages_checked', [])
                        if previous not in (pages if isinstance(pages, list) else []) and (
                            not isinstance(inspected, list) or previous not in inspected):
                            errors.append('prior_page_check_required')
                        else:
                            prior_image = images / f'page-{previous:03}.webp'
                            metadata = image_meta.get(previous, {})
                            if (not prior_image.is_file() or
                                hashlib.sha256(prior_image.read_bytes()).hexdigest() != metadata.get('sha256')):
                                errors.append('prior_page_image_hash_mismatch')
        elif record.get('entry') is not None:
            errors.append('entry_on_nonready_decision')
        if record.get('decision') == 'citation_only' and record.get('image_citation_verified') is not True:
            errors.append('citation_only_without_image_check')
        details.append({'candidate_id': record.get('candidate_id'), 'decision': record.get('decision'),
                        'elapsed_seconds': record.get('elapsed_seconds'), 'problems': errors})
    ready = [r for r in records if r.get('decision') == 'evidence_ready' and isinstance(r.get('entry'), dict)]
    if ready:
        old_worklist = [{'id': x['candidate_id'], 'viewer_page': x['viewer_page'],
                         'cited_beleg_number': x['beleg_number'], 'image_sha256': x['image_sha256']} for x in expected]
        old_reviews = [{'candidate_id': r['candidate_id'], 'entry': r['entry'],
                        'image_sha256': r['image_sha256'], 'image_quote_verified': r['image_quote_verified'],
                        'image_citation_verified': r['image_citation_verified']} for r in ready]
        for row in audit_batch('individual-review', old_worklist, old_reviews, manifest, validator, images, ocr):
            next(d for d in details if d['candidate_id'] == row['candidate_id'])['problems'].extend(row['problems'])
            next(d for d in details if d['candidate_id'] == row['candidate_id'])['warnings'] = row['warnings']
    return {'global_problems': problems, 'decisions': details,
            'ready_count': len(ready), 'total_elapsed_seconds': sum(float(r.get('elapsed_seconds', 0)) for r in records)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--worklist', type=Path, default=ROOT/'local/reviews/ocr-individual-10.worklist.json')
    ap.add_argument('--decisions', type=Path, default=ROOT/'local/reviews/ocr-individual-10.decisions.json')
    ap.add_argument('--output', type=Path, default=ROOT/'local/reviews/ocr-individual-10.audit.json')
    ap.add_argument('--images', type=Path, default=Path('/home/ubuntu/downloads/afd-gutachten-2026/pages'))
    ap.add_argument('--ocr', type=Path, default=Path('/home/ubuntu/downloads/afd-gutachten-2026/ocr/pages'))
    ap.add_argument('--expected-count', type=int, default=10)
    args = ap.parse_args()
    schema = json.loads((ROOT/'data/evidence.schema.json').read_text())
    validator = Draft202012Validator({'$schema': schema['$schema'], '$defs': schema['$defs'], '$ref': '#/$defs/entry'})
    report = audit(json.loads(args.worklist.read_text()), json.loads(args.decisions.read_text()),
                   json.loads((ROOT/'data/ocr_candidates.json').read_text()),
                   json.loads((ROOT/'data/pages.json').read_text()), validator, args.images, args.ocr,
                   expected_count=args.expected_count)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print('Decisions:', len(report['decisions']), 'ready:', report['ready_count'],
          'errors:', len(report['global_problems'])+sum(len(d['problems']) for d in report['decisions']),
          'warnings:', sum(len(d.get('warnings', [])) for d in report['decisions']),
          'measured individual seconds:', report['total_elapsed_seconds'])
    raise SystemExit(1 if report['global_problems'] or any(r['problems'] for r in report['decisions']) else 0)


if __name__ == '__main__':
    main()

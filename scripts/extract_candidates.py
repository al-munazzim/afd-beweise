#!/usr/bin/env python3
"""Find OCR citation anchors for manual review; never publish this output unreviewed."""

import argparse
import json
from pathlib import Path
import re

ANCHOR = re.compile(r'\bBeleg\s*(?:Nr\.?|Nummer)\s*(\d{1,4})\b', re.IGNORECASE)


def candidates_for_page(number, text, page):
    for ordinal, match in enumerate(ANCHOR.finditer(text), 1):
        start = max(0, match.start() - 450)
        end = min(len(text), match.end() + 260)
        yield {
            'id': f'page-{number:03d}-ref-{match.group(1)}-{ordinal:02d}',
            'status': 'unreviewed_ocr_candidate',
            'viewer_page': number,
            'cited_beleg_number': match.group(1),
            'ocr_context': text[start:end],
            'image_url': page['url'],
            'image_sha256': page['sha256'],
        }


def collect(manifest, texts):
    results = []
    for page in manifest['pages']:
        number = page['page']
        text = (texts / f'page-{number:03d}.txt').read_text(encoding='utf-8')
        results.extend(candidates_for_page(number, text, page))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--ocr-pages', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(Path.cwd()) and 'local' not in args.output.resolve().parts:
        parser.error('Candidate output must be placed under local/ (gitignored)')
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    rows = collect(manifest, args.ocr_pages)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')
    print(f'{len(rows)} unreviewed citation anchors across {len(set(row["viewer_page"] for row in rows))} viewer pages → {args.output}')


if __name__ == '__main__':
    main()

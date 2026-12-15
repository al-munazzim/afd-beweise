#!/usr/bin/env python3
"""Build a reproducible manifest from the public viewer bundle and saved images."""

import argparse
import hashlib
import json
from pathlib import Path
import re

BASE = 'https://can-puvg-dfssae-ddlrt.lovable.app'
VIEWER = BASE + '/embed/afd'
BUNDLE_RE = re.compile(r'url:`(/__l5e/assets-v1/[a-f0-9-]+/page-(\d{3})\.webp)`')
EXPECTED_PAGES = 682


def parse_bundle(text):
    matches = BUNDLE_RE.findall(text)
    pages = {int(number): BASE + path for path, number in matches}
    expected = set(range(1, EXPECTED_PAGES + 1))
    if len(matches) != EXPECTED_PAGES or set(pages) != expected:
        raise ValueError(f'Expected {EXPECTED_PAGES} distinct consecutive pages; found {len(matches)} links and {len(pages)} unique pages')
    return pages


def build(bundle, images):
    pages = parse_bundle(bundle.read_text(encoding='utf-8'))
    rows = []
    for number, url in sorted(pages.items()):
        path = images / f'page-{number:03d}.webp'
        data = path.read_bytes()
        if not data.startswith(b'RIFF') or data[8:12] != b'WEBP':
            raise ValueError(f'Invalid WebP page {number}: {path}')
        rows.append({'page': number, 'url': url, 'sha256': hashlib.sha256(data).hexdigest()})
    return {'schema_version': 1, 'source': VIEWER, 'pages': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', required=True, type=Path)
    parser.add_argument('--images', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    result = build(args.bundle, args.images)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Wrote {len(result["pages"])} verified page references to {args.output}')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Download all NIUS viewer pages and assemble a local image-only PDF."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path
import time
from typing import Iterable
from urllib.request import Request, urlopen

from PIL import Image
from pypdf import PdfReader, PdfWriter

if __package__:
    from .build_manifest import parse_bundle, EXPECTED_PAGES
else:
    from build_manifest import parse_bundle, EXPECTED_PAGES


def valid_webp(path):
    if not path.is_file() or path.stat().st_size < 5000:
        return False
    try:
        with Image.open(path) as image:
            return image.format == 'WEBP' and image.size == (1191, 1684)
    except Exception:
        return False


def download_page(number, url, directory):
    dest = directory / f'page-{number:03d}.webp'
    if valid_webp(dest):
        return
    last = None
    for attempt in range(6):
        try:
            req = Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'image/webp,image/*'})
            with urlopen(req, timeout=30) as response:
                if response.status != 200 or 'image/webp' not in response.headers.get('Content-Type', ''):
                    raise ValueError(f'Unexpected HTTP {response.status} or content type')
                content = response.read()
            temp = dest.with_suffix('.part')
            temp.write_bytes(content)
            if not valid_webp(temp):
                raise ValueError(f'Invalid image {number}')
            temp.replace(dest)
            return
        except Exception as exc:
            last = exc
            time.sleep(min(2 ** attempt, 16))
    raise RuntimeError(f'Page {number}: {last}')


def assemble_pdf(images, output, numbers: Iterable[int] = range(1, EXPECTED_PAGES + 1), quality=78):
    writer = PdfWriter()
    numbers = list(numbers)
    for number in numbers:
        image_path = images / f'page-{number:03d}.webp'
        if not valid_webp(image_path):
            raise ValueError(f'Invalid or missing page: {image_path}')
        with Image.open(image_path) as image:
            jpeg = BytesIO()
            image.convert('RGB').save(jpeg, format='JPEG', quality=quality, optimize=True)
            jpeg.seek(0)
        with Image.open(jpeg) as image:
            single = BytesIO()
            image.save(single, format='PDF', resolution=150)
            single.seek(0)
        writer.add_page(PdfReader(single).pages[0])
        if len(writer.pages) % 100 == 0:
            print(f'PDF assembled {len(writer.pages)}/{len(numbers)}', flush=True)
    writer.add_metadata({'/Title': 'Klageerwiderung 4.12.2026 (NIUS-Seitenbilder)',
                         '/Subject': 'Offline reconstruction; not the source PDF'})
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix('.part.pdf')
    with tmp.open('wb') as file:
        writer.write(file)
    with tmp.open('rb') as file:
        if len(PdfReader(file).pages) != len(numbers):
            raise RuntimeError('PDF page-count verification failed')
    tmp.replace(output)
    print(f'PDF complete: {output} ({len(numbers)} pages)', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', required=True, type=Path, help='Local PDF viewer JavaScript bundle')
    parser.add_argument('--output-dir', required=True, type=Path, help='Local, gitignored output root')
    parser.add_argument('--workers', type=int, default=6)
    parser.add_argument('--download-only', action='store_true')
    parser.add_argument('--pdf-only', action='store_true')
    args = parser.parse_args()
    if args.download_only and args.pdf_only:
        parser.error('Choose at most one mode')
    if not 1 <= args.workers <= 12:
        parser.error('--workers must be between 1 and 12')
    urls = parse_bundle(args.bundle.read_text(encoding='utf-8'))
    images = args.output_dir / 'pages'
    images.mkdir(parents=True, exist_ok=True)
    if not args.pdf_only:
        errors = []
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(download_page, n, url, images): n for n, url in urls.items()}
            for done, future in enumerate(as_completed(futures), 1):
                try:
                    future.result()
                except Exception as exc:
                    errors.append(str(exc))
                if done % 50 == 0 or done == len(futures):
                    print(f'Download checked {done}/{len(futures)}; errors={len(errors)}', flush=True)
        if errors:
            raise RuntimeError('; '.join(errors))
    if any(not valid_webp(images / f'page-{n:03d}.webp') for n in urls):
        raise ValueError('One or more pages missing or invalid')
    if not args.download_only:
        assemble_pdf(images, args.output_dir / 'afd-klageerwiderung-rekonstruktion.pdf')


if __name__ == '__main__':
    main()

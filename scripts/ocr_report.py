#!/usr/bin/env python3
"""OCR NIUS viewer WebP pages to page-numbered files and one full-text file."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import subprocess
import time

if __package__:
    from .build_manifest import EXPECTED_PAGES
else:
    from build_manifest import EXPECTED_PAGES


MIN_CHARS = 20  # Image-heavy pages can contain only a header/footer.


def ocr_page(number, images, texts, tessdata):
    source = images / f'page-{number:03d}.webp'
    target = texts / f'page-{number:03d}.txt'
    if not source.is_file():
        raise FileNotFoundError(source)
    if target.is_file() and len(target.read_text(encoding='utf-8').strip()) >= MIN_CHARS:
        return
    last = None
    for _ in range(2):
        try:
            proc = subprocess.run(
                ['tesseract', str(source), 'stdout', '-l', 'deu+eng',
                 '--tessdata-dir', str(tessdata), '--psm', '3'],
                env={**os.environ, 'OMP_THREAD_LIMIT': '1'},
                capture_output=True, timeout=100, check=True,
            )
            text = proc.stdout.decode('utf-8', 'replace').strip()
            if len(text) < MIN_CHARS:
                raise ValueError(f'Only {len(text)} OCR characters')
            temp = target.with_suffix('.part')
            temp.write_text(text + '\n', encoding='utf-8')
            temp.replace(target)
            return
        except Exception as exc:
            last = exc
            time.sleep(2)
    raise RuntimeError(f'Page {number}: {last}')


def combine(texts, output, count=EXPECTED_PAGES):
    sections = ['# Klageerwiderung vom 4. Dezember 2026 — OCR der NIUS-Seitenbilder\n',
                'Automatische Texterkennung; Fehler sind möglich. Seitenzahl bezieht sich auf die Bildfolge im NIUS-Viewer.\n',
                'Quelle: https://can-puvg-dfssae-ddlrt.lovable.app/embed/afd\n']
    sizes = []
    for number in range(1, count + 1):
        page = (texts / f'page-{number:03d}.txt').read_text(encoding='utf-8').strip()
        if len(page) < MIN_CHARS:
            raise ValueError(f'Missing or too short OCR text on page {number}')
        sizes.append(len(page))
        sections.append(f'\n\n===== SEITE {number:03} / {count} =====\n\n{page}\n')
    output.mkdir(parents=True, exist_ok=True)
    tmp = output / 'volltext.part'
    tmp.write_text(''.join(sections), encoding='utf-8')
    tmp.replace(output / 'volltext.txt')
    (output / 'qualitaet.tsv').write_text('seite\tzeichen\tstatus\n' + ''.join(
        f'{number}\t{sizes[number-1]}\t{"pruefen" if sizes[number-1] < 500 else "ok"}\n'
        for number in range(1, count + 1)), encoding='utf-8')
    print(f'OCR complete: {output / "volltext.txt"}; pages={count}; chars={sum(sizes)}; '
          f'low_under_500={sum(size < 500 for size in sizes)}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--tessdata', required=True, type=Path)
    parser.add_argument('--workers', type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.workers <= 8:
        parser.error('--workers must be between 1 and 8')
    texts = args.output / 'pages'
    texts.mkdir(parents=True, exist_ok=True)
    failures = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(ocr_page, n, args.images, texts, args.tessdata): n
                   for n in range(1, EXPECTED_PAGES + 1)}
        for done, future in enumerate(as_completed(futures), 1):
            try:
                future.result()
            except Exception as exc:
                failures.append(str(exc))
            if done % 50 == 0 or done == len(futures):
                print(f'OCR checked {done}/{len(futures)}; failures={len(failures)}', flush=True)
    if failures:
        raise RuntimeError('; '.join(failures))
    combine(texts, args.output)


if __name__ == '__main__':
    main()

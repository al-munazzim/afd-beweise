"""Local-only geometry, sparse OCR retry and bounded review packet generation."""
import csv
import hashlib
import io
import os
import subprocess
from PIL import Image, ImageOps
from rapidfuzz import fuzz
from .discover_quotes import normal


def image(work, n, hashes):
    data = (work / 'pages' / f'page-{n:03}.webp').read_bytes()
    if hashlib.sha256(data).hexdigest() != hashes[n]:
        raise ValueError(f'Unexpected image for page {n}')
    return Image.open(io.BytesIO(data)).convert('RGB')


def regions(im):
    # Broad bands with sustained non-white background, not individual lines of type.
    w, h = im.size
    thumb = im.convert('L').resize((100, 100))
    hits = []
    for y in range(8, 92):
        if sum(thumb.getpixel((x, y)) < 210 for x in range(14, 89)) >= 15:
            if not hits or y - hits[-1][-1] > 3:
                hits.append([])
            hits[-1].append(y)
    return [(w//10, (band[0]-3)*h//100, w*94//100, (band[-1]+4)*h//100)
            for band in hits if len(band) >= 6]


def ocr(im, work, mode):
    data = io.BytesIO()
    im.save(data, format='PNG')
    raw = subprocess.run(['tesseract', 'stdin', 'stdout', '-l', 'deu+eng', '--tessdata-dir',
                          str(work/'ocr/tessdata'), '--psm', str(mode), '-c', 'tessedit_create_tsv=1'],
                         input=data.getvalue(), capture_output=True, timeout=100, check=True,
                         env={**os.environ, 'OMP_THREAD_LIMIT': '1'}).stdout.decode()
    reader = csv.DictReader(io.StringIO(raw), delimiter='\t', quoting=csv.QUOTE_NONE)
    if not reader.fieldnames or 'text' not in reader.fieldnames:
        raise ValueError('Tesseract did not produce TSV')
    return [(r['text'], int(r['top']), int(r['top'])+int(r['height']))
            for r in reader if r['level'] == '5' and r['text']]


def locate(words, phrase):
    seq, coords = '', []
    for word, top, bottom in words:
        token = normal(word)
        seq += token
        coords.extend([(top, bottom)]*len(token))
    q = normal(phrase)
    if not q or not seq or len(seq) < .9*len(q):
        return None
    if len(q) < 8 or seq.find(q) != seq.rfind(q):
        return None
    match = fuzz.partial_ratio_alignment(q, seq, score_cutoff=94)
    if not match or match.dest_end - match.dest_start < .9*len(q):
        return None
    span = coords[match.dest_start:match.dest_end]
    return min(a for a, _ in span), max(b for _, b in span)


def retry(work, pages, hashes, limit):
    bands = []
    for n, text in pages.items():
        for box in regions(image(work, n, hashes)):
            bands.append(((box[3]-box[1])/(len(text)+1), n, box))
    records = []
    for score, n, box in sorted(bands, reverse=True)[:limit]:
        crop = image(work, n, hashes).crop(box)
        im = ImageOps.autocontrast(crop.convert('L')).resize((2*crop.width, 2*crop.height))
        words = ocr(im, work, 11)
        text = ' '.join(w for w, _, _ in words)
        source = normal(pages[n])
        value = normal(text)
        novel = sum(value[i:i+18] not in source for i in range(0, len(value)-17, 18))
        records.append(dict(page=n, box=box, text=text, novel_chunks=novel, density_score=score))
    return len(bands), records


def crops(queue, work, hashes, folder):
    output = []
    cache = {}
    for row in queue:
        for n in sorted(set(row['pages'] + ([row['source_page']] if row['source_page'] else []))):
            im = image(work, n, hashes)
            bounds = None
            if row['pages'] == [n]:
                if n not in cache:
                    cache[n] = ocr(im, work, 3)
                bounds = locate(cache[n], row['text'])
            box = (0, max(0, bounds[0]-200), im.width, min(im.height, bounds[1]+260)) if bounds else (0, 0, *im.size)
            name = f"{row['id']}-{n:03}.png"
            im.crop(box).save(folder/name)
            output.append(dict(id=row['id'], page=n, file=name, box=box, full_page=box == (0, 0, *im.size)))
    return output

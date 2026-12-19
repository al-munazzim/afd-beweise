"""Blind extraction from page OCR; never read evidence in this module."""
from bisect import bisect_right
import hashlib
import re

HEADER = re.compile(r'(?im)^[ \t]*(?:REDEKER.*DAHS|Seite\s+\d+|www\.redeker\.de)[ \t]*$')
LABEL = re.compile(r'Beleg\s*(?:Nr\.?|nummer)?\s*:?\s*(\d+[a-z*]?)', re.I)
SOURCE = re.compile(r'Beleg\s*(?:Nr|nummer)|Plenarprotokoll|Drucksache|abgerufen am|https?://|Wahlprogramm', re.I)
INTRO = re.compile(r'(?:schrieb|erklärte|sagte|äußerte|postete|lautet|wie folgt|zitiert)\b[^:]{0,110}:\s*$', re.I)
QUOTE = re.compile(r'„([^„“”]{1,6000})[“”]|»([^»«]{1,6000})«|«([^»«]{1,6000})»|"([^"]{1,3000})"')


def normal(text):
    return re.sub(r'[\W_]', '', text.casefold())


def blocks(pages):
    numbers = sorted(pages)
    offsets, parts = [], []
    length = 0
    for n in numbers:
        part = HEADER.sub('', pages[n]).strip() + '\n\n'
        offsets.append(length)
        parts.append(part)
        length += len(part)
    text = ''.join(parts)
    rows = []

    def page(pos):
        return numbers[bisect_right(offsets, pos) - 1]

    def emit(start, end, value, kind):
        left, right = text[max(0, start-200):start], text[end:end+400]
        following = re.split(r'[„"»«]', right, maxsplit=1)[0]
        label = LABEL.search(following)
        source = SOURCE.search(following)
        intro = bool(INTRO.search(left))
        standalone = bool(re.search(r'(?:^|\n|:)\s*(?:\(\d+\))?\s*$', left))
        if kind == 'paragraph' and not (intro or source):
            return
        if not normal(value) or page(end-1) - page(start) > 2:
            return
        spans = list(range(page(start), page(end-1)+1))
        score = 30*standalone + 25*bool(source) + 15*intro + 10*(kind == 'quote') + 10*(len(normal(value)) >= 60)
        key = hashlib.sha256(f'{start}:{end}:{value}'.encode()).hexdigest()[:16]
        rows.append(dict(id=key, pages=spans, kind=kind, text=value.strip(), before=left, after=right,
                         label=label[1] if label else None, source_page=page(end+source.start()) if source else None,
                         score=score, standalone=standalone, intro=intro))

    spans = []
    for match in QUOTE.finditer(text):
        value = next(g for g in match.groups() if g is not None)
        if LABEL.search(value):
            continue
        emit(match.start(), match.end(), value, 'quote')
        spans.append(match.span())
    # Conservative fallback for missing quotation marks, not overlapping a parsed block.
    cursor = 0
    for para in re.finditer(r'\S.*?(?=\n\s*\n|\Z)', text, re.S):
        while cursor < len(spans) and spans[cursor][1] <= para.start():
            cursor += 1
        if cursor < len(spans) and spans[cursor][0] < para.end():
            continue
        if len(para[0]) >= 40 and not SOURCE.search(para[0]):
            emit(para.start(), para.end(), para[0], 'paragraph')
    return rows

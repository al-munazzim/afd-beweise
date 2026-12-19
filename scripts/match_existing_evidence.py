"""Soft matching. Keep even strong matches for later inspection."""
import re
from rapidfuzz import fuzz, process
from .discover_quotes import normal


def rank(rows, evidence):
    choices = {e['id']: normal(e['quote']) for e in evidence}
    index = {e['id']: e for e in evidence}
    result = []
    for row in rows:
        q = normal(row['text'])
        candidates = process.extract(q, choices, scorer=fuzz.ratio, score_cutoff=78, limit=None)
        bucket = 'review'
        matches = []
        for _, score, key in candidates:
            if score < (100 if len(q) < 14 else 85):
                continue
            e = index[key]
            local = bool(set(row['pages']).intersection(e['page_refs']))
            same = any(c['viewer_page'] == row['source_page'] and c['beleg_number'] == row['label']
                       for c in e['filing_citations'])
            matches.append([key, round(score, 2), local, same])
            if local and same and score >= 94 and len(q) >= 14:
                bucket = 'likely_known'
            elif bucket == 'review':
                bucket = 'overlap'
        # Check both directions: the OCR block may be an excerpt or a longer printing.
        found = {m[0] for m in matches}
        if len(q) >= 30:
            for key, text in choices.items():
                if key not in found and len(text) >= 30 and (text in q or q in text):
                    e = index[key]
                    matches.append([key, round(fuzz.ratio(q, text), 2),
                                    bool(set(row['pages']).intersection(e['page_refs'])),
                                    any(c['viewer_page'] == row['source_page'] and c['beleg_number'] == row['label']
                                        for c in e['filing_citations'])])
                    bucket = 'overlap'
        if len(matches) > 1:
            bucket = 'overlap'
        bonus = {'review': 20, 'overlap': 0, 'likely_known': -40}[bucket]
        short = row['kind'] == 'quote' and len(q) < 60 and row['standalone']
        direct = short and re.match(r'^[\s.!?:;]*(?:Materialsammlung|Belegkonvolut|Beleg\s*Nr|Plenarprotokoll|Drucksache)',
                                    row['after'], re.I)
        if short and len(q) < 30 and bucket == 'review':
            phrase = re.findall(r'\w+', row['text'].casefold())
            pages = set(row['pages'])
            for key, text in choices.items():
                e = index[key]
                if not phrase or pages.isdisjoint(e['page_refs']):
                    continue
                words = re.findall(r'\w+', e['quote'].casefold())
                if any(words[i:i + len(phrase)] == phrase for i in range(len(words) - len(phrase) + 1)):
                    same = any(c['viewer_page'] == row['source_page'] and c['beleg_number'] == row['label']
                               for c in e['filing_citations'])
                    matches.append([key, round(fuzz.ratio(q, text), 2), True, same])
                    bucket, bonus = 'overlap', 0
        boost = 30 if direct and bucket == 'review' else 0
        result.append(dict(row, matches=matches, bucket=bucket, short_direct=bool(boost),
                           priority=row['score']+bonus+boost))
    return sorted(result, key=lambda r: (-r['priority'], r['pages'][0], r['id']))

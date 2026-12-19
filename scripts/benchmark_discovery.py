"""Run from repo root: python -m scripts.benchmark_discovery --help."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
from rapidfuzz import fuzz
from .build_manifest import EXPECTED_PAGES
from .discover_quotes import blocks, normal
from .extract_quote_crops import crops, retry
from .match_existing_evidence import rank


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


SHORTLIST = 95


def benchmark(rows, evidence, count=100, *, selected=None):
    if not 0 < count <= len(evidence):
        raise ValueError('Invalid holdout size')
    hidden = selected if selected is not None else sorted(evidence, key=lambda e: digest('blind-v1:' + e['id']))[:count]
    ids = {e['id'] for e in hidden}
    ranking = rank(rows, [e for e in evidence if e['id'] not in ids])
    pages = defaultdict(list)
    for position, row in enumerate(ranking, 1):
        for n in row['pages']:
            pages[n].append((position, row))
    hits, choices = [], []
    for e in hidden:
        q = normal(e['quote'])
        options = set()
        for n in e['page_refs']:
            for position, row in pages[n]:
                sim = fuzz.ratio(q, normal(row['text']))
                if sim >= (100 if len(q) < 14 else 90):
                    options.add((sim, -position))
        groups = ['hidden', 'short' if len(q) < 60 else 'long']
        if len(e['page_refs']) > 1:
            groups.append('multiple_page_refs')
        if not e['filing_citations']:
            groups.append('unnumbered')
        if re.search('screenshot|bildschirm', e['notes'] or '', re.I):
            groups.append('screenshot_note')
        hit = dict(id=e['id'], groups=groups, found=False, queue_hits=False, shortlist=False, top100=False)
        hits.append(hit)
        choices.append(sorted(options, reverse=True))

    # Reroute earlier matches only when a path ends at a free block.
    owners = {}

    def augment(index, seen):
        for sim, negative in choices[index]:
            position = -negative
            block = ranking[position-1]['id']
            if block in seen:
                continue
            seen.add(block)
            if block not in owners or augment(owners[block][0], seen):
                owners[block] = (index, sim, position)
                return True
        return False

    for index in range(len(hits)):
        augment(index, set())
    for block, (index, sim, position) in owners.items():
        row = ranking[position-1]
        hits[index].update(found=True, block=block, similarity=sim, rank=position,
                           queue_hits=row['bucket'] != 'likely_known', shortlist=row['priority'] >= SHORTLIST,
                           top100=position <= 100)
    summary = {}
    for group in sorted({g for h in hits for g in h['groups']}):
        subset = [h for h in hits if group in h['groups']]
        summary[group] = dict(total=len(subset), **{k: sum(h[k] for h in subset) for k in ('found', 'queue_hits', 'shortlist', 'top100')})
    return summary, hits


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)+'\n', encoding='utf8')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--work', type=Path, required=True, help='local input root with pages/ and ocr/')
    ap.add_argument('--run', required=True, help='new private subdirectory name under local/discovery/')
    ap.add_argument('--holdout', type=int, default=100)
    ap.add_argument('--offset', type=int, default=0, help='skip this many IDs in the deterministic holdout order')
    ap.add_argument('--retry', type=int, default=12, help='max image bands to re-OCR; zero skips visual lane')
    ap.add_argument('--crops', type=int, default=10, help='max text candidates to crop')
    args = ap.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]*', args.run) or min(args.retry, args.crops) < 0:
        ap.error('Use a simple run name and non-negative limits')
    folder = Path('local/discovery') / args.run
    folder.mkdir(parents=True, exist_ok=False, mode=0o700)
    work = args.work
    manifest = json.loads(Path('data/pages.json').read_text())['pages']
    hashes = {p['page']: p['sha256'] for p in manifest}
    if sorted(hashes) != list(range(1, EXPECTED_PAGES+1)) or len(manifest) != EXPECTED_PAGES:
        raise ValueError('Incomplete manifest')
    pages = {n: (work/'ocr/pages'/f'page-{n:03}.txt').read_text(encoding='utf8') for n in sorted(hashes)}
    if any(not t.strip() for t in pages.values()):
        raise ValueError('Empty OCR page')
    rows = blocks(pages)
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Block ID collision')
    evidence_text = Path('data/evidence.json').read_text(encoding='utf8')
    evidence = json.loads(evidence_text)['entries']
    if args.offset < 0 or args.offset + args.holdout > len(evidence):
        ap.error('Holdout outside evidence range')
    ordered = sorted(evidence, key=lambda e: digest('blind-v1:' + e['id']))
    metrics, hits = benchmark(rows, evidence, args.holdout, selected=ordered[args.offset:args.offset+args.holdout])
    ranked = rank(rows, evidence)
    queue = [r for r in ranked if r['bucket'] != 'likely_known']
    shortlist = [r for r in queue if r['priority'] >= SHORTLIST]
    screens = [e for e in evidence if re.search('screenshot|bildschirm', e['notes'] or '', re.I)
               or any(c['reference_kind'] == 'filing_screenshot' for c in e.get('unnumbered_citations', []))]
    if screens:
        extra, screen_hits = benchmark(rows, evidence, len(screens), selected=screens)
        metrics['screen_proxy_separate'] = extra['hidden']
        save(folder/'screens.json', screen_hits)
    save(folder/'blocks.json', ranked)
    save(folder/'holdout.json', hits)
    save(folder/'shortlist.json', shortlist)
    bands, retries = retry(work, pages, hashes, args.retry) if args.retry else (None, [])
    save(folder/'regions.json', retries)
    packets = crops(shortlist[:args.crops], work, hashes, folder)
    save(folder/'crops.json', packets)
    summary = dict(pages=len(pages), evidence=len(evidence), evidence_sha256=digest(evidence_text),
                   offset=args.offset, short_direct=sum(r['short_direct'] for r in ranked),
                   ocr_sha256=digest(json.dumps(pages, sort_keys=True)), blocks=len(rows),
                   kinds=dict(Counter(r['kind'] for r in rows)), buckets=dict(Counter(r['bucket'] for r in ranked)),
                   shortlist=len(shortlist), shortlist_pages=len({p for r in shortlist for p in r['pages']}),
                   shortlist_review=sum(r['bucket'] == 'review' for r in shortlist), benchmark=metrics,
                   bands=bands, retried=len(retries), novel_bands=sum(r['novel_chunks'] >= 3 for r in retries),
                   packets=len({r['id'] for r in packets}), images=len(packets), full_pages=sum(r['full_page'] for r in packets))
    save(folder/'report.json', summary)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()

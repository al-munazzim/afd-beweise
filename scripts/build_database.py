#!/usr/bin/env python3
"""Build the public SQLite index from reviewed evidence and labeled OCR anchors."""

import argparse
import hashlib
from datetime import date
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

PAGE_URL = re.compile(r'^https://can-puvg-dfssae-ddlrt\.lovable\.app/__l5e/assets-v1/[a-f0-9-]+/page-(\d{3})\.webp$')
HASH = re.compile(r'^[a-f0-9]{64}$')
TYPES = {'social-post', 'video', 'speech', 'interview', 'press', 'party-document', 'other', 'unknown'}
ROLES = {'attributed_author', 'speaker', 'mentioned', 'publisher'}
REFERENCE_KINDS = {'parliamentary_record', 'parliamentary_document', 'party_program', 'expert_report', 'filing_screenshot'}

SCHEMA = '''
PRAGMA foreign_keys=ON;
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE pages(page INTEGER PRIMARY KEY, source_url TEXT NOT NULL, sha256 TEXT NOT NULL);
CREATE TABLE actors(id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('person','organization')),
                    name TEXT NOT NULL, search_key TEXT NOT NULL);
CREATE TABLE actor_aliases(actor_id TEXT NOT NULL REFERENCES actors(id), alias TEXT NOT NULL,
                           search_key TEXT NOT NULL, PRIMARY KEY(actor_id, alias));
CREATE TABLE sources(id TEXT PRIMARY KEY, type TEXT NOT NULL, platform TEXT, publisher_actor_id TEXT REFERENCES actors(id),
                     title TEXT NOT NULL, identifier TEXT, url TEXT, archive_url TEXT,
                     published_on TEXT, accessed_on TEXT, verification TEXT NOT NULL);
CREATE TABLE topics(id TEXT PRIMARY KEY, label TEXT NOT NULL);
CREATE TABLE evidence(id TEXT PRIMARY KEY, quote TEXT NOT NULL, claim_in_filing TEXT NOT NULL,
                      editorial_assessment TEXT, occurred_start TEXT, occurred_end TEXT, date_precision TEXT NOT NULL,
                      date_basis TEXT NOT NULL, reviewer TEXT NOT NULL, notes TEXT NOT NULL);
CREATE TABLE evidence_pages(evidence_id TEXT NOT NULL REFERENCES evidence(id),
                            page INTEGER NOT NULL REFERENCES pages(page), PRIMARY KEY(evidence_id,page));
CREATE TABLE evidence_actors(evidence_id TEXT NOT NULL REFERENCES evidence(id),
                             actor_id TEXT NOT NULL REFERENCES actors(id), role TEXT NOT NULL,
                             PRIMARY KEY(evidence_id,actor_id,role));
CREATE TABLE evidence_sources(evidence_id TEXT NOT NULL REFERENCES evidence(id),
                              source_id TEXT NOT NULL REFERENCES sources(id), PRIMARY KEY(evidence_id,source_id));
CREATE TABLE evidence_topics(evidence_id TEXT NOT NULL REFERENCES evidence(id),
                             topic_id TEXT NOT NULL REFERENCES topics(id), PRIMARY KEY(evidence_id,topic_id));
CREATE TABLE filing_citations(evidence_id TEXT NOT NULL REFERENCES evidence(id),
                              collection TEXT NOT NULL, collection_date TEXT,
                              beleg_number TEXT NOT NULL, viewer_page INTEGER NOT NULL REFERENCES pages(page),
                              PRIMARY KEY(evidence_id,collection,beleg_number,viewer_page));
CREATE TABLE unnumbered_citations(evidence_id TEXT NOT NULL REFERENCES evidence(id),
                                  viewer_page INTEGER NOT NULL REFERENCES pages(page),
                                  reference_kind TEXT NOT NULL CHECK(reference_kind IN ('parliamentary_record','parliamentary_document','party_program','expert_report','filing_screenshot')),
                                  reference_text TEXT NOT NULL,
                                  PRIMARY KEY(evidence_id,viewer_page,reference_kind,reference_text));
CREATE TABLE ocr_candidates(id TEXT PRIMARY KEY, viewer_page INTEGER NOT NULL REFERENCES pages(page),
                            beleg_number TEXT NOT NULL, ocr_excerpt TEXT NOT NULL,
                            status TEXT NOT NULL CHECK(status IN ('ocr_unverified','citation_checked','needs_adjudication','image_reviewed','rejected')),
                            batch_id TEXT NOT NULL, rejection_reason TEXT,
                            review_note TEXT, reviewed_on TEXT);
CREATE INDEX ocr_candidates_by_page ON ocr_candidates(viewer_page);
CREATE TABLE page_progress(page INTEGER PRIMARY KEY REFERENCES pages(page),
                           ocr_anchor_count INTEGER NOT NULL CHECK(ocr_anchor_count>=0),
                           indexed_ocr_count INTEGER NOT NULL CHECK(indexed_ocr_count>=0),
                           image_checked_count INTEGER NOT NULL CHECK(image_checked_count>=0),
                           full_review_status TEXT NOT NULL CHECK(full_review_status IN ('not_reviewed','complete')));
CREATE TABLE page_discovery_scans(page INTEGER PRIMARY KEY REFERENCES pages(page),
                                  image_sha256 TEXT NOT NULL,
                                  status TEXT NOT NULL CHECK(status='image_sighted_for_anchor_discovery'),
                                  reviewer TEXT NOT NULL, reviewed_on TEXT NOT NULL, note TEXT NOT NULL);
CREATE TABLE page_single_read_sightings(page INTEGER PRIMARY KEY REFERENCES pages(page),
                                        image_sha256 TEXT NOT NULL,
                                        status TEXT NOT NULL CHECK(status='image_sighted_single_read'),
                                        reviewer TEXT NOT NULL, reviewed_on TEXT NOT NULL, note TEXT NOT NULL);
CREATE TABLE page_discovery_evidence(evidence_id TEXT PRIMARY KEY REFERENCES evidence(id),
                                     citation_page INTEGER NOT NULL REFERENCES page_discovery_scans(page));
CREATE INDEX filing_citations_by_number ON filing_citations(beleg_number);
CREATE INDEX sources_by_platform ON sources(platform,id);
CREATE INDEX sources_by_publisher ON sources(publisher_actor_id,id);
CREATE INDEX evidence_by_date ON evidence(occurred_start,occurred_end);
CREATE INDEX evidence_actors_by_actor ON evidence_actors(actor_id,evidence_id);
CREATE INDEX evidence_sources_by_source ON evidence_sources(source_id,evidence_id);
CREATE INDEX sources_by_type ON sources(type,id);
CREATE INDEX actor_aliases_by_key ON actor_aliases(search_key);
CREATE INDEX evidence_topics_by_topic ON evidence_topics(topic_id,evidence_id);
'''


def search_key(value):
    value = unicodedata.normalize('NFKD', value.casefold())
    return ' '.join(''.join(c for c in value if not unicodedata.combining(c)).split())


def day(value):
    if value is not None:
        if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            raise ValueError(f'Invalid ISO date: {value!r}')
        date.fromisoformat(value)
    return value


def insert_consistent(conn, table, columns, values, key):
    existing = conn.execute(f'SELECT {columns} FROM {table} WHERE id=?', (key,)).fetchone()
    if existing is None:
        placeholders = ','.join('?' for _ in values)
        conn.execute(f'INSERT INTO {table} VALUES ({placeholders})', values)
    elif existing != tuple(values):
        raise ValueError(f'Conflicting {table} definition for {key}')


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':')).encode('utf-8')).hexdigest()


def validate_page_discovery(conn, audit, entries, candidates, pages):
    """Validate public provenance against actual entries, not private-review assertions."""
    if not isinstance(audit, dict) or set(audit) != {'schema_version', 'entries'} or audit['schema_version'] != 1 or not isinstance(audit['entries'], list):
        raise ValueError('Invalid page discovery audit')
    by_id = {entry['id']: entry for entry in entries}
    if len(by_id) != len(entries):
        raise ValueError('Duplicate evidence ID')
    seen = set()
    approved_id = 'filing-p505-b242a-brandner-video'
    approved_hash = 'c0f326f8a0f6e5eadaa673fc47579f3a1518a2ad0ac1ce1b6b9523910e0310f0'
    # Frozen by the private integrator; public hashes alone do not prove private review.
    approved_files = {
        'decision_file_sha256': '13b224d91f066410c40ac86b01b926c1c163c429a64a558bc108de3b0295e4b3',
        'qc_file_sha256': 'd192c0a210f4d4bc0c93e017863c9da6c324adb0e2faba2ac221f01bea51ce8c',
        'gate_file_sha256': '1d8632f0da499bd8d42617f883b8e8059bb7c7ed3bdcbc4a9a1fa6a0ba280025',
    }
    if (approved_id in by_id) != bool(audit['entries']):
        raise ValueError('Image-discovered evidence requires its public provenance audit')
    required = {'entry_id', 'beleg_number_exact', 'provenance', 'heading_page', 'quote_page',
                'citation_page', 'next_item_pages', 'image_sha256_by_page', 'entry_canonical_sha256',
                'quote_utf8_sha256', 'decision_file_sha256', 'qc_file_sha256', 'gate_file_sha256',
                'qc', 'gate', 'original_source_verification'}
    for row in audit['entries']:
        if not isinstance(row, dict) or set(row) != required:
            raise ValueError('Invalid page discovery audit fields')
        eid = row['entry_id']
        if eid in seen or eid != approved_id or eid not in by_id:
            raise ValueError('Duplicate or absent page discovery evidence ID')
        seen.add(eid)
        entry = by_id[eid]
        if (row['provenance'] != 'image_discovery' or row['beleg_number_exact'] != '242a'
                or (row['heading_page'], row['quote_page'], row['citation_page'], row['next_item_pages']) != (503, 504, 505, [505, 506])
                or entry['page_refs'] != [504, 505] or len(entry['filing_citations']) != 1
                or entry['filing_citations'][0]['viewer_page'] != 505
                or entry['filing_citations'][0]['beleg_number'] != '242a'):
            raise ValueError('Page discovery Beleg/page mismatch')
        if (row['entry_canonical_sha256'] != approved_hash or row['entry_canonical_sha256'] != canonical_hash(entry)
                or row['quote_utf8_sha256'] != hashlib.sha256(entry['quote'].encode('utf-8')).hexdigest()):
            raise ValueError('Page discovery entry/quote hash mismatch')
        if row['image_sha256_by_page'] != {str(p): pages[p - 1]['sha256'] for p in (503, 504, 505, 506)}:
            raise ValueError('Page discovery image hash mismatch')
        if (row['qc'] != 'pass' or row['gate'] != 'approve' or row['original_source_verification'] != 'filing_only'
                or len(entry['sources']) != 1 or entry['sources'][0]['verification'] != 'filing_only'
                or any(row[k] != value for k, value in approved_files.items())
                or len(set(approved_files.values())) != 3):
            raise ValueError('Page discovery provenance invalid')
        if any(c['viewer_page'] == 505 and c['beleg_number'] == '242a' for c in candidates['entries']):
            raise ValueError('Page discovery OCR candidate collision')
        if not conn.execute('SELECT 1 FROM page_discovery_scans WHERE page=505').fetchone():
            raise ValueError('Page discovery citation page missing scan')
        conn.execute('INSERT INTO page_discovery_evidence VALUES (?,?)', (eid, 505))


def populate(conn, manifest, evidence, candidates=None, inventory=None, page_reviews=None,
             page_scans=None, page_scan_audit=None, page_discovery_audit=None, page_single_reads=None):
    candidates = candidates or {'schema_version': 1, 'entries': []}
    inventory = inventory or {'schema_version': 1, 'pages': [{'page': p['page'], 'image_sha256': p['sha256'], 'ocr_anchor_count': 0} for p in manifest['pages']]}
    page_reviews = page_reviews or {'schema_version': 1, 'completed_pages': []}
    page_scans = page_scans if page_scans is not None else {'schema_version': 1, 'scans': []}
    page_scan_audit = page_scan_audit if page_scan_audit is not None else {'schema_version': 1, 'entries': []}
    page_discovery_audit = page_discovery_audit if page_discovery_audit is not None else {'schema_version': 1, 'entries': []}
    page_single_reads = page_single_reads if page_single_reads is not None else {'schema_version': 1, 'sightings': []}
    pages = manifest['pages']
    if len(pages) != 682 or [row['page'] for row in pages] != list(range(1, 683)):
        raise ValueError('Expected exactly 682 ordered pages')
    if evidence['schema_version'] != 2 or manifest['schema_version'] != 1:
        raise ValueError('Unsupported schema version')
    if candidates['schema_version'] != 1 or inventory['schema_version'] != 1 or page_reviews['schema_version'] != 1 or page_scans['schema_version'] != 1:
        raise ValueError('Unsupported workflow schema version')
    if len(inventory['pages']) != 682 or [r['page'] for r in inventory['pages']] != list(range(1, 683)):
        raise ValueError('OCR inventory must cover 682 ordered pages')
    if any(r['image_sha256'] != pages[i]['sha256'] or not isinstance(r['ocr_anchor_count'], int) or r['ocr_anchor_count'] < 0
           for i, r in enumerate(inventory['pages'])):
        raise ValueError('OCR inventory does not match the page manifest')
    conn.executescript(SCHEMA)
    conn.executemany('INSERT INTO metadata VALUES (?, ?)', [
        ('schema_version', '2'), ('source_viewer', manifest['source']),
        ('publication_policy', 'reviewed_evidence_and_labeled_ocr_anchors'),
        ('filing_date', '2026-12-04'),
    ])
    for row in pages:
        match = PAGE_URL.fullmatch(row['url'])
        if not match or int(match.group(1)) != row['page'] or not HASH.fullmatch(row['sha256']):
            raise ValueError(f'Invalid page metadata: {row["page"]}')
        conn.execute('INSERT INTO pages VALUES (?, ?, ?)', (row['page'], row['url'], row['sha256']))
    if set(page_scans) != {'schema_version', 'scans'} or not isinstance(page_scans['scans'], list):
        raise ValueError('Invalid page scans document')
    if (not isinstance(page_scan_audit, dict) or set(page_scan_audit) != {'schema_version', 'entries'}
            or page_scan_audit['schema_version'] != 1 or not isinstance(page_scan_audit['entries'], list)):
        raise ValueError('Invalid page scan audit document')
    audited = {}
    required_audit = {'page', 'image_sha256', 'first_pass_record_sha256', 'first_reviewer_handle',
                      'qc_record_sha256', 'qc_reviewer_handle', 'qc'}
    for record in page_scan_audit['entries']:
        if not isinstance(record, dict) or not required_audit <= set(record) or set(record) - required_audit - {'corrected_record_sha256'}:
            raise ValueError('Invalid page scan audit fields')
        number = record['page']
        if type(number) is not int or number not in range(1, 683) or number in audited:
            raise ValueError(f'Invalid or duplicate page scan audit: {number}')
        if (not isinstance(record['image_sha256'], str) or
                record['image_sha256'] != pages[number - 1]['sha256']):
            raise ValueError(f'Page scan audit image mismatch: {number}')
        for field in ('first_pass_record_sha256', 'qc_record_sha256', 'corrected_record_sha256'):
            if field in record and (not isinstance(record[field], str) or not HASH.fullmatch(record[field])):
                raise ValueError(f'Invalid page scan audit hash: {number} / {field}')
        for field in ('first_reviewer_handle', 'qc_reviewer_handle'):
            handle = record[field]
            if (not isinstance(handle, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{2,63}', handle)
                    or handle.casefold() in {'qc', 'reviewer', 'bild-qc', 'unabhängige bild-qc'}):
                raise ValueError(f'Invalid page scan audit reviewer handle: {number} / {field}')
        if record['first_reviewer_handle'].casefold() == record['qc_reviewer_handle'].casefold() or record['qc'] != 'pass':
            raise ValueError(f'Page scan audit requires independent QC pass: {number}')
        audited[number] = record
    scan_numbers = {row['page'] for row in page_scans['scans'] if isinstance(row, dict) and 'page' in row}
    if scan_numbers != set(audited) or len(page_scans['scans']) != len(audited):
        raise ValueError('Page scans and independent audit must match exactly')
    seen_scans = set()
    for row in page_scans['scans']:
        if not isinstance(row, dict) or set(row) != {'page', 'image_sha256', 'status', 'reviewer', 'reviewed_on', 'note'}:
            raise ValueError('Invalid page scan fields')
        number = row['page']
        if type(number) is not int or number not in range(1, 683) or number in seen_scans:
            raise ValueError(f'Invalid or duplicate page scan: {number}')
        seen_scans.add(number)
        if row['image_sha256'] != pages[number - 1]['sha256'] or row['image_sha256'] != audited[number]['image_sha256']:
            raise ValueError(f'Page scan image hash mismatch: {number}')
        if row['status'] != 'image_sighted_for_anchor_discovery':
            raise ValueError(f'Invalid page scan status: {number}')
        if not isinstance(row['reviewer'], str) or not row['reviewer'].strip():
            raise ValueError(f'Page scan needs independent reviewer: {number}')
        if row['reviewer'] != audited[number]['qc_reviewer_handle']:
            raise ValueError(f'Page scan reviewer must match independent QC handle: {number}')
        if not isinstance(row['reviewed_on'], str) or not row['reviewed_on']:
            raise ValueError(f'Page scan needs a date: {number}')
        day(row['reviewed_on'])
        note = row['note']
        # Fixed public process note: free text could leak an unquoted private passage.
        if note != 'Seite zur Ankersuche am Bild gesichtet.':
            raise ValueError(f'Invalid public page scan note: {number}')
        conn.execute('INSERT INTO page_discovery_scans VALUES (?,?,?,?,?,?)',
                     (number, row['image_sha256'], row['status'], row['reviewer'].strip(), row['reviewed_on'], note.strip()))
    if (not isinstance(page_single_reads, dict) or set(page_single_reads) != {'schema_version', 'sightings'}
            or type(page_single_reads['schema_version']) is not int or page_single_reads['schema_version'] != 1
            or not isinstance(page_single_reads['sightings'], list)):
        raise ValueError('Invalid single-read sightings document')
    seen_single = set()
    for row in page_single_reads['sightings']:
        if not isinstance(row, dict) or set(row) != {'page', 'image_sha256', 'status', 'reviewer', 'reviewed_on', 'note'}:
            raise ValueError('Invalid single-read sighting fields')
        number = row['page']
        if type(number) is not int or number not in range(1, 683) or number in seen_single or number in seen_scans:
            raise ValueError(f'Invalid, duplicate or overlapping single-read page: {number}')
        seen_single.add(number)
        if row['image_sha256'] != pages[number - 1]['sha256']:
            raise ValueError(f'Single-read image hash mismatch: {number}')
        if row['status'] != 'image_sighted_single_read':
            raise ValueError(f'Invalid single-read status: {number}')
        handle = row['reviewer']
        if (not isinstance(handle, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{2,63}', handle)
                or handle.casefold() in {'qc', 'reviewer', 'bild-qc'}):
            raise ValueError(f'Invalid single-read reviewer: {number}')
        if not isinstance(row['reviewed_on'], str) or not row['reviewed_on']:
            raise ValueError(f'Invalid single-read date: {number}')
        day(row['reviewed_on'])
        if row['note'] != 'Seite einmalig zur Ankersuche am Bild gesichtet; keine Vollseitenprüfung.':
            raise ValueError(f'Invalid public single-read note: {number}')
        conn.execute('INSERT INTO page_single_read_sightings VALUES (?,?,?,?,?,?)',
                     (number, row['image_sha256'], row['status'], handle, row['reviewed_on'], row['note']))
    for entry in evidence['entries']:
        eid = entry['id']
        if entry['verification_status'] != 'reviewed':
            raise ValueError(f'Unreviewed entry must remain in local/, not public evidence.json: {eid}')
        if not entry.get('reviewer') or not entry['quote'].strip() or not entry['claim_in_filing'].strip():
            raise ValueError(f'Reviewed entry missing reviewer, quote or attribution: {eid}')
        refs = entry['page_refs']
        if not refs or len(refs) != len(set(refs)) or any(n not in range(1, 683) for n in refs):
            raise ValueError(f'Invalid page references: {eid}')
        unnumbered = entry.get('unnumbered_citations', [])
        if not entry['filing_citations'] and not unnumbered:
            raise ValueError(f'Missing citation: {eid}')
        start, end = day(entry['occurred_start']), day(entry['occurred_end'])
        precision = entry['date_precision']
        if (start is None) != (end is None) or (start is not None and end is not None and start > end):
            raise ValueError(f'Invalid date interval: {eid}')
        if (precision == 'unknown') != (start is None):
            raise ValueError(f'Date precision contradicts interval: {eid}')
        if precision not in {'day', 'month', 'year', 'range', 'unknown'}:
            raise ValueError(f'Invalid date precision: {eid}')
        if precision == 'day' and start != end:
            raise ValueError(f'Day precision must be one day: {eid}')
        if entry['date_basis'] not in {'attributed_in_filing', 'primary_checked'}:
            raise ValueError(f'Invalid date provenance: {eid}')
        conn.execute('INSERT INTO evidence VALUES (?,?,?,?,?,?,?,?,?,?)', (
            eid, entry['quote'], entry['claim_in_filing'], entry.get('editorial_assessment'),
            start, end, precision, entry['date_basis'], entry['reviewer'], entry.get('notes', ''),
        ))
        conn.executemany('INSERT INTO evidence_pages VALUES (?,?)', [(eid, n) for n in refs])
        for citation in entry['filing_citations']:
            if (citation['viewer_page'] not in refs or not citation['collection'].strip()
                    or not re.fullmatch(r'\d+[a-z*]?', citation['beleg_number'])):
                raise ValueError(f'Invalid filing citation: {eid}')
            conn.execute('INSERT INTO filing_citations VALUES (?,?,?,?,?)', (
                eid, citation['collection'], day(citation['collection_date']),
                citation['beleg_number'], citation['viewer_page'],
            ))
        for citation in unnumbered:
            if (set(citation) != {'viewer_page', 'reference_kind', 'reference_text'}
                    or citation['viewer_page'] not in refs
                    or citation['reference_kind'] not in REFERENCE_KINDS
                    or not isinstance(citation['reference_text'], str)
                    or not citation['reference_text'].strip()):
                raise ValueError(f'Invalid unnumbered citation: {eid}')
            conn.execute('INSERT INTO unnumbered_citations VALUES (?,?,?,?)',
                         (eid, citation['viewer_page'], citation['reference_kind'], citation['reference_text']))
        for actor in entry['actors']:
            aid = actor['id']
            if actor['kind'] not in {'person', 'organization'} or actor['role'] not in ROLES:
                raise ValueError(f'Invalid actor kind/role: {aid}')
            insert_consistent(conn, 'actors', 'id,kind,name,search_key',
                              (aid, actor['kind'], actor['name'], search_key(actor['name'])), aid)
            conn.execute('INSERT INTO evidence_actors VALUES (?,?,?)', (eid, aid, actor['role']))
            for alias in actor.get('aliases', []):
                values = (aid, alias, search_key(alias))
                prior = conn.execute('SELECT search_key FROM actor_aliases WHERE actor_id=? AND alias=?', (aid, alias)).fetchone()
                if prior is None:
                    conn.execute('INSERT INTO actor_aliases VALUES (?,?,?)', values)
                elif prior[0] != values[2]:
                    raise ValueError(f'Conflicting actor alias: {aid} / {alias}')
        if not entry['sources']:
            raise ValueError(f'Missing source attribution: {eid}')
        for source in entry['sources']:
            sid = source['id']
            if source['type'] not in TYPES or source['verification'] not in {'filing_only', 'primary_checked'}:
                raise ValueError(f'Invalid source: {sid}')
            for field in ('url', 'archive_url'):
                if source[field] is not None and not source[field].startswith('https://'):
                    raise ValueError(f'Invalid source {field}: {sid}')
            publisher = source['publisher_actor_id']
            if publisher is not None and not conn.execute('SELECT 1 FROM actors WHERE id=?', (publisher,)).fetchone():
                raise ValueError(f'Unknown source publisher: {sid} / {publisher}')
            values = (sid, source['type'], source['platform'], publisher, source['title'],
                      source['identifier'], source['url'], source['archive_url'],
                      day(source['published_on']), day(source['accessed_on']), source['verification'])
            insert_consistent(conn, 'sources',
                              'id,type,platform,publisher_actor_id,title,identifier,url,archive_url,published_on,accessed_on,verification', values, sid)
            conn.execute('INSERT INTO evidence_sources VALUES (?,?)', (eid, sid))
        for topic in entry['topics']:
            insert_consistent(conn, 'topics', 'id,label', (topic['id'], topic['label']), topic['id'])
            conn.execute('INSERT INTO evidence_topics VALUES (?,?)', (eid, topic['id']))
    validate_page_discovery(conn, page_discovery_audit, evidence['entries'], candidates, pages)
    by_anchor = {r['id']: r for r in candidates['entries']}
    seen_candidate_ids = set()
    for row in candidates['entries']:
        candidate_id, number = row['id'], row['viewer_page']
        match = re.fullmatch(r'page-(\d{3})-ref-(\d+)-(\d{2})', candidate_id)
        if not match or int(match.group(1)) != number or match.group(2) != row['beleg_number'].removesuffix('*'):
            raise ValueError(f'Candidate ID/page/Beleg mismatch: {candidate_id}')
        if candidate_id in seen_candidate_ids or number not in range(1, 683):
            raise ValueError(f'Duplicate or invalid OCR candidate: {candidate_id}')
        seen_candidate_ids.add(candidate_id)
        if row['image_sha256'] != pages[number - 1]['sha256'] or not row['ocr_excerpt'].strip() or not row['batch_id'].strip():
            raise ValueError(f'Invalid OCR candidate provenance: {candidate_id}')
        if row['status'] not in {'ocr_unverified', 'citation_checked', 'needs_adjudication', 'image_reviewed', 'rejected'}:
            raise ValueError(f'Invalid OCR candidate status: {candidate_id}')
        if row['status'] == 'rejected' and not row.get('rejection_reason', '').strip():
            raise ValueError(f'Rejected candidate needs a reason: {candidate_id}')
        if row['status'] != 'rejected' and row.get('rejection_reason'):
            raise ValueError(f'Non-rejected candidate cannot have a rejection reason: {candidate_id}')
        if row['status'] in {'citation_checked', 'needs_adjudication'}:
            if not isinstance(row.get('review_note'), str) or not row['review_note'].strip() or not row.get('reviewed_on'):
                raise ValueError(f'Intermediate image-review status needs a dated explanation: {candidate_id}')
            day(row['reviewed_on'])
        elif row.get('review_note') or row.get('reviewed_on'):
            raise ValueError(f'Unexpected review explanation on candidate status: {candidate_id}')
        checked_citation = conn.execute(
            'SELECT 1 FROM filing_citations WHERE viewer_page=? AND beleg_number=?',
            (number, row['beleg_number'])).fetchone()
        if row['status'] == 'image_reviewed' and not checked_citation:
            raise ValueError(f'Promoted candidate without matching checked citation: {candidate_id}')
        # Repeated labels can cite a repost without printing the quote again.
        if 'distinct_from' in row:
            sibling = by_anchor.get(row['distinct_from'])
            if not (checked_citation and row['status'] == 'citation_checked' and sibling
                    and sibling['status'] == 'image_reviewed' and sibling['viewer_page'] == number
                    and sibling['beleg_number'] == row['beleg_number']
                    and sibling['ocr_excerpt'] != row['ocr_excerpt']):
                raise ValueError(f'Invalid separate occurrence: {candidate_id}')
        elif row['status'] in {'ocr_unverified', 'citation_checked', 'needs_adjudication'} and checked_citation:
            raise ValueError(f'OCR candidate already has a checked citation: {candidate_id}')
        conn.execute('INSERT INTO ocr_candidates VALUES (?,?,?,?,?,?,?,?,?)',
                     (candidate_id, number, row['beleg_number'], row['ocr_excerpt'], row['status'],
                      row['batch_id'], row.get('rejection_reason'), row.get('review_note'), row.get('reviewed_on')))
    completed = set()
    for row in page_reviews['completed_pages']:
        number = row['page']
        if number in completed or number not in range(1, 683) or not row['reviewer'].strip() or not row['reviewed_on']:
            raise ValueError(f'Invalid or duplicate full-page review: {number}')
        day(row['reviewed_on'])
        completed.add(number)
        if conn.execute("SELECT 1 FROM ocr_candidates WHERE viewer_page=? AND status IN ('ocr_unverified','needs_adjudication')", (number,)).fetchone():
            raise ValueError(f'Page marked complete despite pending OCR candidate: {number}')
    conn.executemany('INSERT INTO page_progress VALUES (?,?,?,?,?)', [
        (row['page'], row['ocr_anchor_count'],
         conn.execute("SELECT COUNT(*) FROM ocr_candidates WHERE viewer_page=? AND status IN ('ocr_unverified','citation_checked','needs_adjudication')", (row['page'],)).fetchone()[0],
         conn.execute('SELECT COUNT(*) FROM evidence_pages WHERE page=?', (row['page'],)).fetchone()[0],
         'complete' if row['page'] in completed else 'not_reviewed')
        for row in inventory['pages']
    ])
    conn.commit()
    if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or conn.execute('PRAGMA foreign_key_check').fetchone():
        raise ValueError('SQLite integrity check failed')
    return conn.execute('SELECT COUNT(*) FROM evidence').fetchone()[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--evidence', required=True, type=Path)
    parser.add_argument('--candidates', required=True, type=Path)
    parser.add_argument('--inventory', required=True, type=Path)
    parser.add_argument('--page-reviews', required=True, type=Path)
    parser.add_argument('--page-scans', type=Path, default=Path('data/page_scans.json'))
    parser.add_argument('--page-scan-audit', type=Path, default=Path('data/page_scan_pilot_20261217_audit.json'))
    parser.add_argument('--page-single-reads', type=Path, default=Path('data/page_single_read_sightings.json'))
    parser.add_argument('--page-discovery-audit', type=Path, default=Path('data/page_discovery_242a_quote_audit.json'))
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    evidence = json.loads(args.evidence.read_text(encoding='utf-8'))
    candidates = json.loads(args.candidates.read_text(encoding='utf-8'))
    inventory = json.loads(args.inventory.read_text(encoding='utf-8'))
    page_reviews = json.loads(args.page_reviews.read_text(encoding='utf-8'))
    page_scans = json.loads(args.page_scans.read_text(encoding='utf-8'))
    page_scan_audit = json.loads(args.page_scan_audit.read_text(encoding='utf-8'))
    page_single_reads = json.loads(args.page_single_reads.read_text(encoding='utf-8'))
    page_discovery_audit = json.loads(args.page_discovery_audit.read_text(encoding='utf-8'))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = args.output.with_suffix('.part.sqlite')
    temp.unlink(missing_ok=True)
    try:
        conn = sqlite3.connect(temp)
        try:
            count = populate(conn, manifest, evidence, candidates, inventory, page_reviews, page_scans, page_scan_audit, page_discovery_audit, page_single_reads)
            active_candidates = conn.execute("SELECT COUNT(*) FROM ocr_candidates WHERE status IN ('ocr_unverified','citation_checked','needs_adjudication')").fetchone()[0]
        finally:
            conn.close()
        temp.replace(args.output)
    finally:
        temp.unlink(missing_ok=True)
    print(f'Public SQLite v2: 682 page references, {count} image-reviewed entries, '
          f'{active_candidates} OCR citation hints without approved quotation → {args.output}')


if __name__ == '__main__':
    main()

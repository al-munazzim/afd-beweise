#!/usr/bin/env python3
"""Build the public read-only SQLite artifact from reviewed records only."""

import argparse
import json
from pathlib import Path
import re
import sqlite3

PAGE_URL = re.compile(r'^https://can-puvg-dfssae-ddlrt\.lovable\.app/__l5e/assets-v1/[a-f0-9-]+/page-(\d{3})\.webp$')
HASH = re.compile(r'^[a-f0-9]{64}$')

SCHEMA = '''
PRAGMA foreign_keys=ON;
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE pages(page INTEGER PRIMARY KEY, source_url TEXT NOT NULL, sha256 TEXT NOT NULL);
CREATE TABLE evidence(
    id TEXT PRIMARY KEY, source_type TEXT NOT NULL, primary_source_url TEXT,
    quote TEXT NOT NULL, claim_in_filing TEXT NOT NULL, editorial_assessment TEXT,
    reviewer TEXT NOT NULL, notes TEXT NOT NULL DEFAULT ''
);
CREATE TABLE evidence_pages(
    evidence_id TEXT NOT NULL REFERENCES evidence(id), page INTEGER NOT NULL REFERENCES pages(page),
    PRIMARY KEY(evidence_id, page)
);
CREATE TABLE evidence_people(
    evidence_id TEXT NOT NULL REFERENCES evidence(id), name TEXT NOT NULL,
    PRIMARY KEY(evidence_id, name)
);
CREATE TABLE evidence_organizations(
    evidence_id TEXT NOT NULL REFERENCES evidence(id), name TEXT NOT NULL,
    PRIMARY KEY(evidence_id, name)
);
CREATE INDEX evidence_pages_by_page ON evidence_pages(page);
CREATE INDEX evidence_people_by_name ON evidence_people(name);
'''


def populate(conn, manifest, evidence):
    pages = manifest['pages']
    if len(pages) != 682 or [row['page'] for row in pages] != list(range(1, 683)):
        raise ValueError('Expected exactly 682 ordered pages')
    if evidence['schema_version'] != 1 or manifest['schema_version'] != 1:
        raise ValueError('Unsupported schema version')
    conn.executescript(SCHEMA)
    conn.executemany('INSERT INTO metadata VALUES (?, ?)', [
        ('schema_version', '1'), ('source_viewer', manifest['source']),
        ('publication_policy', 'reviewed_entries_only'),
    ])
    for row in pages:
        match = PAGE_URL.fullmatch(row['url'])
        if not match or int(match.group(1)) != row['page'] or not HASH.fullmatch(row['sha256']):
            raise ValueError(f'Invalid page metadata: {row["page"]}')
        conn.execute('INSERT INTO pages VALUES (?, ?, ?)', (row['page'], row['url'], row['sha256']))
    for entry in evidence['entries']:
        if entry['verification_status'] != 'reviewed':
            raise ValueError(f'Unreviewed entry must remain in local/, not public evidence.json: {entry["id"]}')
        if not entry.get('reviewer') or not entry['quote'].strip() or not entry['claim_in_filing'].strip():
            raise ValueError(f'Reviewed entry missing reviewer, quote or attribution: {entry["id"]}')
        refs = entry['page_refs']
        if not refs or len(refs) != len(set(refs)) or any(n not in range(1, 683) for n in refs):
            raise ValueError(f'Invalid page references: {entry["id"]}')
        conn.execute('INSERT INTO evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?)', (
            entry['id'], entry['source_type'], entry['primary_source_url'], entry['quote'],
            entry['claim_in_filing'], entry.get('editorial_assessment'), entry['reviewer'],
            entry.get('notes', ''),
        ))
        conn.executemany('INSERT INTO evidence_pages VALUES (?, ?)', [(entry['id'], n) for n in refs])
        for table, names in [('evidence_people', entry['people']),
                             ('evidence_organizations', entry.get('organizations', []))]:
            conn.executemany(f'INSERT INTO {table} VALUES (?, ?)',
                             [(entry['id'], name) for name in sorted(set(names))])
    conn.commit()
    if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
        raise ValueError('SQLite integrity check failed')
    return conn.execute('SELECT COUNT(*) FROM evidence').fetchone()[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--evidence', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    evidence = json.loads(args.evidence.read_text(encoding='utf-8'))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = args.output.with_suffix('.part.sqlite')
    temp.unlink(missing_ok=True)
    try:
        conn = sqlite3.connect(temp)
        try:
            count = populate(conn, manifest, evidence)
        finally:
            conn.close()
        temp.replace(args.output)
    finally:
        temp.unlink(missing_ok=True)
    print(f'Public SQLite: 682 page references, {count} reviewed entries → {args.output}')


if __name__ == '__main__':
    main()

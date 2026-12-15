/* Static, read-only viewer. Never render unreviewed OCR as evidence. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  let pages = [];
  let entries = [];
  let offset = 0;
  const batch = 24;
  const sourcePrefix = 'https://can-puvg-dfssae-ddlrt.lovable.app/__l5e/assets-v1/';

  function sourceLink(page) {
    if (!page || !Number.isInteger(page.page) || !page.url.startsWith(sourcePrefix) ||
        !/^https:\/\/can-puvg-dfssae-ddlrt\.lovable\.app\/__l5e\/assets-v1\/[a-f0-9-]+\/page-\d{3}\.webp$/.test(page.url)) {
      return null;
    }
    return page.url;
  }

  function renderPages() {
    const list = $('pages');
    list.replaceChildren();
    for (const page of pages.slice(offset, offset + batch)) {
      const li = document.createElement('li');
      const a = document.createElement('a');
      a.textContent = `Seite ${page.page}`;
      a.href = sourceLink(page) || '#';
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      li.append(a);
      const small = document.createElement('small');
      small.textContent = `SHA-256: ${page.sha256.slice(0, 16)}…`;
      li.append(small);
      list.append(li);
    }
    $('status').textContent = pages.length ? `${pages.length} Seiten indexiert · Anzeige ${offset + 1}–${Math.min(offset + batch, pages.length)}` : 'Keine Seiten verfügbar.';
    $('prev').disabled = offset === 0;
    $('next').disabled = offset + batch >= pages.length;
  }

  function renderEntries() {
    const query = $('search').value.toLocaleLowerCase('de').trim();
    const filtered = entries.filter(entry => entry.verification_status === 'reviewed' &&
      [entry.people.join(' '), (entry.organizations || []).join(' '), entry.source_type, entry.quote]
        .join(' ').toLocaleLowerCase('de').includes(query));
    $('entries').replaceChildren();
    for (const entry of filtered) {
      const li = document.createElement('li');
      const title = document.createElement('strong');
      title.textContent = entry.people.join(', ') || entry.source_type;
      li.append(title);
      const text = document.createElement('p');
      text.textContent = entry.quote;
      li.append(text);
      for (const number of entry.page_refs) {
        const page = pages[number - 1];
        const url = sourceLink(page);
        if (!url || page.page !== number) continue;
        const a = document.createElement('a');
        a.textContent = `Quelle: Seite ${number}`;
        a.href = url;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        li.append(a, document.createTextNode(' '));
      }
      $('entries').append(li);
    }
    $('entry-status').textContent = filtered.length ? `${filtered.length} geprüfte Belege gefunden.` : 'Noch keine geprüften Belege veröffentlicht.';
  }

  $('prev').addEventListener('click', () => { offset = Math.max(0, offset - batch); renderPages(); });
  $('next').addEventListener('click', () => { offset += batch; renderPages(); });
  $('open').addEventListener('click', () => {
    const number = Number($('page').value);
    const page = pages[number - 1];
    if (!Number.isInteger(number) || !page || page.page !== number || !sourceLink(page)) {
      $('status').textContent = 'Bitte eine gültige Seitenzahl von 1 bis 682 eingeben.';
      return;
    }
    window.open(page.url, '_blank', 'noopener,noreferrer');
  });
  $('search').addEventListener('input', renderEntries);
  Promise.all([
    fetch('data/pages.json').then(response => { if (!response.ok) throw Error('Seitenindex nicht verfügbar'); return response.json(); }),
    fetch('data/evidence.json').then(response => { if (!response.ok) throw Error('Belegindex nicht verfügbar'); return response.json(); })
  ]).then(([manifest, evidence]) => {
    pages = manifest.pages;
    entries = evidence.entries;
    renderPages();
    renderEntries();
  }).catch(() => {
    $('status').textContent = 'Index konnte nicht geladen werden. Bitte später erneut versuchen.';
    $('entry-status').textContent = 'Belegindex nicht verfügbar.';
  });
})();

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Check source/PDF integrity, review coverage, evidence pages, and generated links."""
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from build_site import ROOT, catalog, load_reviews, SECTIONS

class Document(HTMLParser):
    def __init__(self):
        super().__init__(); self.links=[]; self.ids=set(); self.duplicates=[]; self.paper_ids=[]
    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if 'id' in attrs:
            if attrs['id'] in self.ids:self.duplicates.append(attrs['id'])
            self.ids.add(attrs['id'])
        if tag == 'article' and 'paper-card' in attrs.get('class', '').split():
            self.paper_ids.append(attrs.get('data-id'))
        for name in ['href','src']:
            if name in attrs:self.links.append(attrs[name])

def main():
    papers,reviews=load_reviews()
    paper_ids={p['id'] for p in papers}
    assert len(paper_ids)==len(papers), 'Duplicate paper IDs'
    assert paper_ids==set(reviews), 'Paper/review ID mismatch'
    deployed_catalog=json.loads((ROOT/'_site/catalog.json').read_text(encoding='utf-8'))
    catalog_ids=[p['id'] for p in deployed_catalog['papers']]
    assert len(catalog_ids)==len(set(catalog_ids)), 'Duplicate catalog IDs'
    assert set(catalog_ids)==paper_ids, 'Source/catalog ID mismatch'
    assert deployed_catalog==catalog(papers,reviews), 'Stale catalog metadata, statistics, papers, or reviews'
    expected_pdfs={f'{paper_id}.pdf' for paper_id in paper_ids}
    assert {p.name for p in (ROOT/'_site/pdfs').glob('*.pdf')}==expected_pdfs, 'Missing or stale deployed PDFs'
    expected_pages={f'{paper_id}.html' for paper_id in paper_ids}
    assert {p.name for p in (ROOT/'_site/papers').glob('*.html')}==expected_pages, 'Missing or stale reading pages'
    hashes=set()
    for p in papers:
        source=ROOT/p['local_path'];raw=source.read_bytes()
        assert raw.startswith(b'%PDF-'), source
        digest=hashlib.sha256(raw).hexdigest()
        assert digest==p['sha256'] and len(raw)==p['bytes'], source
        assert digest not in hashes, 'Duplicate PDF'
        hashes.add(digest)
        for evidence in reviews[p['id']]['evidence']:
            assert evidence.get('section') and evidence.get('note'), (p['id'],evidence)
            pages=evidence['pages']; assert isinstance(pages,list) and pages,(p['id'],pages)
            assert all(isinstance(n,int) and 1<=n<=p['pages'] for n in pages),(p['id'],pages)
        deployed=ROOT/'_site/pdfs'/f'{p["id"]}.pdf'
        assert hashlib.sha256(deployed.read_bytes()).hexdigest()==digest, deployed
    docs={}
    for f in (ROOT/'_site').rglob('*.html'):
        doc=Document();doc.feed(f.read_text(encoding='utf-8'))
        assert not doc.duplicates,(f,doc.duplicates)
        docs[f.resolve()]=doc
    index=docs[(ROOT/'_site/index.html').resolve()]
    assert len(index.paper_ids)==len(set(index.paper_ids)), 'Duplicate home-page paper IDs'
    assert set(index.paper_ids)==paper_ids, 'Source/home-page ID mismatch'
    release=docs[(ROOT/'_site/release.html').resolve()]
    assert {'current-snapshot','release-v1-0-0','method'}<=release.ids, 'Missing snapshot or release history'
    count=0
    for f,doc in docs.items():
        for link in doc.links:
            parsed=urlsplit(link)
            if parsed.scheme or parsed.netloc:continue
            target=(f.parent/unquote(parsed.path)).resolve() if parsed.path else f
            if target.is_dir():target=target/'index.html'
            assert target.exists(),(f,link)
            if parsed.fragment and target.suffix=='.html':
                assert unquote(parsed.fragment) in docs[target].ids,(f,link)
            count+=1
    for p in papers:
        doc=docs[(ROOT/'_site/papers'/f'{p["id"]}.html').resolve()]
        assert all(k in doc.ids for k,_,_ in SECTIONS),p['id']
    print(f'PASS: {len(papers)} reviews and catalog entries, {len(hashes)} source/deployed PDF hashes, evidence pages, {len(docs)} HTML documents, {count} local links.')

if __name__=='__main__':main()

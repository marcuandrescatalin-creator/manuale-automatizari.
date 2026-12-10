import json,re,io,os,hashlib,concurrent.futures
from pathlib import Path
from urllib.parse import urljoin,urlsplit,unquote
from functools import lru_cache
import requests,fitz
from PIL import Image
from bs4 import BeautifulSoup
root=Path(__file__).resolve().parent
site=root/'site'
catalog=json.loads((root/'catalog.json').read_text(encoding='utf-8'))
limit=60*1024*1024
def match(model,text):
    parts=re.findall(r'[A-Za-z]+|\d+',model)
    return bool(re.search(r'(?<![A-Za-z0-9])'+r'[\s\-_/]*'.join(map(re.escape,parts))+r'(?![A-Za-z0-9])',text,re.I))
def fetch(url):
    if urlsplit(url).scheme!='https': raise ValueError('HTTPS required')
    with requests.get(url,timeout=(8,30),stream=True,headers={'User-Agent':'TechnicalManualCatalog/1.0'}) as r:
        r.raise_for_status()
        data=bytearray()
        for chunk in r.iter_content(65536):
            data.extend(chunk)
            if len(data)>limit: raise ValueError('File exceeds 60 MiB')
        return bytes(data)
@lru_cache(maxsize=128)
def page_html(url):
    return fetch(url)
def links(url,model,aliases=()):
    soup=BeautifulSoup(page_html(url),'html.parser')
    for a in soup.find_all('a',href=True):
        href=urljoin(url,a['href'])
        label=a.get_text(' ',strip=True)
        context=''
        for ancestor in list(a.parents)[:4]:
            candidate=ancestor.get_text(' ',strip=True)
            if len(candidate)>300: break
            context=candidate
        decoded=unquote(href).lower()
        is_document=any(k in decoded for k in ('.pdf','/files/','/descarga/','attachments.getfile','/download/manuals/','/media/document/','file=','fileuploader/download','/api/media-revision-files/'))
        if urlsplit(href).scheme=='https' and is_document and any(match(m,label+' '+context+' '+unquote(href)) for m in (model,*aliases)):
            yield href
def photos(url,e,follow=True):
    # Inspect at most a few model-specific product links on a catalog page.
    # Images still need an exact model identifier in their own metadata.
    soup=BeautifulSoup(page_html(url),'html.parser')
    model=e['model']
    for img in soup.find_all('img'):
        alt=img.get('alt','')+' '+img.get('title','')
        for attr in ('data-src','data-original','src'):
            source=img.get(attr,'')
            if not source or source.startswith('data:'): continue
            href=urljoin(url,source)
            if urlsplit(href).scheme!='https': continue
            name=unquote(urlsplit(href).path.rsplit('/',1)[-1])
            # Only exact model identifiers in the source itself; no generic first image.
            if not (match(model,alt) or match(model,name)): continue
            if 'Placă' in e['kind'] and re.search(r'(?i)motor|operator|kit|gearbox|motoreductor',alt+' '+name) and not re.search(r'(?i)board|pcb|panel|placa|central|cuadro|steuerung|scheda|carte|centrala|control',alt+' '+name): continue
            # Do not silently substitute another model's photograph.
            conflicts=[other['model'] for other in catalog if other['brand']==e['brand'] and other['model']!=model and len(other['model'])>len(model) and match(other['model'],alt+' '+name)]
            if conflicts: continue
            if re.search(r'(?i)logo|icon|banner|thumb-placeholder|noimage|placeholder',alt+' '+name): continue
            if re.search(r'(?i)replacement for|replaces|replaced by|substitut|remplac|ersetzt|sostitui|compatible with|compatibil',alt+' '+name): continue
            yield href
    if follow:
        seen=set()
        for a in soup.find_all('a',href=True):
            href=urljoin(url,a['href'])
            if urlsplit(href).scheme!='https' or urlsplit(href).netloc!=urlsplit(url).netloc: continue
            if href==url or href in seen or not match(model,a.get_text(' ',strip=True)+' '+unquote(urlsplit(href).path)): continue
            if not re.search(r'(?i)product|produs|producto|control|central|plac|board|spare|scheda|cuadro|steuerung|eletron|electron|/p/',href): continue
            if re.search(r'(?i)\.pdf(?:$|\?)|#|cart|wishlist|compare|login',href): continue
            seen.add(href)
            if len(seen)>4: break
            try: yield from photos(href,e,False)
            except Exception: continue
def one(e):
    ident=e['id']; dest=site/'assets'/ident; dest.mkdir(parents=True,exist_ok=True)
    row={k:e[k] for k in ('id','brand','model','kind')}
    row.update(pages=0,localPdf='',image='')
    report={'id':ident,'pdf':'missing','photo':'missing','errors':[]}
    candidates=([e['pdf']] if e['pdf'] else [])+e.get('extraPdfs',[])
    # Try explicit sources first; fallback to indexed archives only if needed.
    def pdf_candidates():
        yield from dict.fromkeys(candidates)
        for index in dict.fromkeys(([e['index']] if e['index'] else [])+e.get('extraIndexes',[])):
            try: yield from links(index,e['model'],e.get('manualAliases',[]))
            except Exception as exc: report['errors'].append(f'{index}: {exc}')
    for url in pdf_candidates():
        try:
            raw=fetch(url)
            if not raw.startswith(b'%PDF'): raise ValueError('Not a PDF')
            with fitz.open(stream=raw,filetype='pdf') as d:
                if d.needs_pass or not len(d): raise ValueError('Unreadable PDF')
                sample='\n'.join(d[i].get_text() for i in range(len(d)))
                if not any(match(m,sample) for m in [e['model'],*e.get('manualAliases',[])]): raise ValueError('Exact model or verified alternate designation not found in PDF')
                if len(d)<2 or re.search(r'(?i)declaration of conformity|d[eé]claration de conformit[eé]',sample[:250]) and not re.search(r'(?i)installation|installer|manual|instruction|programming|montage|instalaci|instala[cç][aã]o|kullan|anleitung',sample): raise ValueError('Not an installation or instruction manual')
                pages=len(d)
            (dest/'manual.pdf').write_bytes(raw)
            row.update(pages=pages,localPdf=f'assets/{ident}/manual.pdf')
            report.update(pdf='imported; review exact revision',pdf_source=url,pages=pages,sha256=hashlib.sha256(raw).hexdigest())
            break
        except Exception as exc: report['errors'].append(f'{url}: {exc}')
    def photo_candidates():
        if e['photo']: yield e['photo']
        for index in e.get('photoPages',[]):
            try: yield from photos(index,e)
            except Exception as exc: report['errors'].append(f'{index}: {exc}')
    for photo_url in photo_candidates():
        try:
            raw=fetch(photo_url)
            with Image.open(io.BytesIO(raw)) as im:
                im.load()
                if min(im.size)<120: raise ValueError('Image too small')
                im=im.convert('RGB'); im.thumbnail((1400,1400)); im.save(dest/'photo.jpg',quality=92,optimize=True)
            row['image']=f'assets/{ident}/photo.jpg'
            report.update(photo='imported from explicit source; visual review required',photo_source=photo_url)
            break
        except Exception as exc: report['errors'].append(str(exc))
    print(ident,report['pdf'],report['photo'],flush=True)
    return row,report
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
    pairs=list(pool.map(one,catalog))
rows=[p[0] for p in pairs]
report=[p[1] for p in pairs]
(site/'data.js').write_text('window.CATALOG = '+json.dumps(rows,ensure_ascii=False)+';\n',encoding='utf-8')
(root/'raport-import.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
print('Catalog:',len(rows),'PDF:',sum(bool(r['pages']) for r in rows),'Photos:',sum(bool(r['image']) for r in rows))

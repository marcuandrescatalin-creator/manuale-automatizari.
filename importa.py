import json,re,io,os,hashlib,concurrent.futures
from pathlib import Path
from urllib.parse import urljoin,urlsplit
import requests,fitz
from PIL import Image
from bs4 import BeautifulSoup
root=Path(__file__).resolve().parent
site=root/'site'
catalog=json.loads((root/'catalog.json').read_text(encoding='utf-8'))
limit=25*1024*1024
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
            if len(data)>limit: raise ValueError('File exceeds 25 MiB')
        return bytes(data)
def links(url,model):
    soup=BeautifulSoup(fetch(url),'html.parser')
    for a in soup.find_all('a',href=True):
        href=urljoin(url,a['href'])
        label=a.get_text(' ',strip=True)
        if urlsplit(href).scheme=='https' and '.pdf' in urlsplit(href).path.lower() and match(model,label+' '+href):
            yield href
def one(e):
    ident=e['id']; dest=site/'assets'/ident; dest.mkdir(parents=True,exist_ok=True)
    row={k:e[k] for k in ('id','brand','model','kind')}
    row.update(pages=0,localPdf='',image='')
    report={'id':ident,'pdf':'missing','photo':'missing','errors':[]}
    candidates=[e['pdf']] if e['pdf'] else []
    if e['index']:
        try: candidates.extend(links(e['index'],e['model']))
        except Exception as exc: report['errors'].append(str(exc))
    for url in dict.fromkeys(candidates):
        try:
            raw=fetch(url)
            if not raw.startswith(b'%PDF'): raise ValueError('Not a PDF')
            with fitz.open(stream=raw,filetype='pdf') as d:
                if d.needs_pass or not len(d): raise ValueError('Unreadable PDF')
                sample='\n'.join(d[i].get_text() for i in range(min(8,len(d))))
                if not match(e['model'],sample): raise ValueError('Model not found in first 8 pages')
                pages=len(d)
            (dest/'manual.pdf').write_bytes(raw)
            row.update(pages=pages,localPdf=f'assets/{ident}/manual.pdf')
            report.update(pdf='imported; review exact revision',pdf_source=url,pages=pages,sha256=hashlib.sha256(raw).hexdigest())
            break
        except Exception as exc: report['errors'].append(f'{url}: {exc}')
    if e['photo']:
        try:
            raw=fetch(e['photo'])
            with Image.open(io.BytesIO(raw)) as im:
                im.load()
                if min(im.size)<120: raise ValueError('Image too small')
                im=im.convert('RGB'); im.thumbnail((1400,1400)); im.save(dest/'photo.jpg',quality=92,optimize=True)
            row['image']=f'assets/{ident}/photo.jpg'
            report.update(photo='imported from explicit source; visual review required',photo_source=e['photo'])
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

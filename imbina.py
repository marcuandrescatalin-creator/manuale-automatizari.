"""Merge catalog metadata and only assets that actually exist in a build."""
import json, shutil, sys
from pathlib import Path
root=Path(__file__).resolve().parent
site=root/'site'
previous=root/'previous'
def read_rows(directory):
    p=directory/'data.js'
    if not p.exists(): return {}
    raw=p.read_text(encoding='utf-8').strip()
    if not raw.startswith('window.CATALOG = '): raise ValueError(f'Bad catalog: {p}')
    return {e['id']:e for e in json.loads(raw[len('window.CATALOG = '):].rstrip(';'))}
def available(row, directory, key, ident):
    value=row.get(key,'')
    expected=f'assets/{ident}/'+('manual.pdf' if key=='localPdf' else 'photo.jpg')
    if value!=expected or not (directory/value).is_file(): return ''
    if key=='localPdf' and (not isinstance(row.get('pages'),int) or row['pages']<1): return ''
    return value
catalog=json.loads((root/'catalog.json').read_text(encoding='utf-8'))
older=read_rows(previous)
newer={} if '--catalog-only' in sys.argv else read_rows(site)
result=[]
for e in catalog:
    ident=e['id']
    row={k:e[k] for k in ('id','brand','model','kind')}
    row.update(pages=0,localPdf='',image='')
    for key in ('localPdf','image'):
        for data,folder in ((newer,site),(older,previous)):
            source=data.get(ident,{})
            rel=available(source,folder,key,ident)
            if not rel: continue
            if folder!=site:
                (site/rel).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(folder/rel,site/rel)
            row[key]=rel
            if key=='localPdf': row['pages']=source['pages']
            break
    result.append(row)
if not (site/'pdfjs/build/pdf.mjs').exists() and (previous/'pdfjs/build/pdf.mjs').exists():
    shutil.copytree(previous/'pdfjs',site/'pdfjs',dirs_exist_ok=True)
(site/'data.js').write_text('window.CATALOG = '+json.dumps(result,ensure_ascii=False)+';\n',encoding='utf-8')
# Embed the catalog in the HTML itself, so cached data.js cannot show an older list.
html=site/'index.html'
markup=html.read_text(encoding='utf-8')
payload=json.dumps(result,ensure_ascii=True).replace('<','\\u003c')
marker='<script src="data.js"></script>'
if marker not in markup: raise ValueError('Catalog script marker missing')
html.write_text(markup.replace(marker,'<script>window.CATALOG = '+payload+';</script>',1),encoding='utf-8')
from collections import Counter
print('Counts by brand:',dict(Counter(r['brand'] for r in result)))
print('Catalog:',len(result),'PDF:',sum(bool(r['pages']) for r in result),'Photos:',sum(bool(r['image']) for r in result))

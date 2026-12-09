"""Download authentic manufacturer logos to local, inert PNG files."""
import io,json,shutil,concurrent.futures
from pathlib import Path
import requests
from PIL import Image,ImageChops
root=Path(__file__).resolve().parent
out=root/'site'/'assets'/'logos'
out.mkdir(parents=True,exist_ok=True)
sources={
 'BFT':['https://upload.wikimedia.org/wikipedia/commons/2/2c/Bft-Automation-Logo.png'],
 'ERREKA':['https://errekagroup.talentclue.com/system/files/erreka_logoa.jpg'],
 'FAAC':['https://www.faac.co.uk/Apps/FAAC/Content/images/faac-logo.png','https://i.vimeocdn.com/portrait/8892779_640x640?region=us&sig=dfd2aaffb3ab6f4dea096a08eeafcb390f88740c29f18503c5148b20f7234685&v=1'],
 'MOTORLINE':['https://cdnw1.omeuwebsite.com/users/novodaportas/other/logotipo_motorline.jpg'],
 'NICE':['https://www.dom6tm.fr/img/cms/nice.jpg'],
 'PNI':['https://www.wimo.com/media/wysiwyg/category-blocks/manufacturer/PNI.png'],
}
def one(pair):
    brand,urls=pair
    path=out/(brand.lower()+'.png')
    old=root/'previous'/'assets'/'logos'/path.name
    if old.is_file():
        try:
            with Image.open(old) as im: im.verify()
            shutil.copyfile(old,path)
            return brand,{'status':'preserved'}
        except Exception: pass
    errors=[]
    for url in urls:
        try:
            with requests.get(url,timeout=(8,20),stream=True,headers={'User-Agent':'TechnicalManualCatalog/1.0'}) as r:
                r.raise_for_status()
                raw=bytearray()
                for chunk in r.iter_content(65536):
                    raw.extend(chunk)
                    if len(raw)>5*1024*1024: raise ValueError('Logo too large')
            with Image.open(io.BytesIO(raw)) as im:
                im.load()
                if min(im.size)<30: raise ValueError('Logo too small')
                im=im.convert('RGBA')
                base=Image.new('RGBA',im.size,'white')
                base.alpha_composite(im)
                rgb=base.convert('RGB')
                diff=ImageChops.difference(rgb,Image.new('RGB',rgb.size,'white')).convert('L').point(lambda p:255 if p>25 else 0)
                bounds=diff.getbbox()
                if not bounds: raise ValueError('Empty logo')
                rgb=rgb.crop(bounds)
                rgb.thumbnail((650,340),Image.Resampling.LANCZOS)
                canvas=Image.new('RGB',(rgb.width+24,rgb.height+24),'white')
                canvas.paste(rgb,(12,12))
                canvas.save(path,format='PNG',optimize=True)
            return brand,{'status':'downloaded','source':url}
        except Exception as exc: errors.append(str(exc))
    return brand,{'status':'unavailable','errors':errors}
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    report=dict(pool.map(one,sources.items()))
(root/'raport-logo.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
print('Manufacturer logos:',json.dumps(report,ensure_ascii=False))

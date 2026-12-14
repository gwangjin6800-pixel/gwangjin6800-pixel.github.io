"""Build offline ANYWEAR logo classifier. No private data, executable downloads or user images."""
import argparse, base64, hashlib, io, json, os, re, tarfile
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np
from PIL import Image
from resvg_py import svg_to_bytes


parser=argparse.ArgumentParser()
parser.add_argument('--cache',type=Path,required=True)
parser.add_argument('--offline',action='store_true')

args=parser.parse_args()
cache=args.cache.resolve()
cache.mkdir(exist_ok=True,parents=True)
def fetch(name,url,limit=2000000):
    path=cache/name
    if args.offline:
        return path.read_bytes()
    with urlopen(url,timeout=45) as res:
        if urlparse(res.url).hostname!=urlparse(url).hostname: raise ValueError('redirect')
        data=res.read(limit+1)
    if not 0<len(data)<=limit: raise ValueError('download size')
    path.write_bytes(data)
    return data

# Only exact, independently indexed label lines. No arbitrary code from the feeds.
sources={}
for k in ('clothes','shoes','sports'):
    raw=fetch(k+'.json','https://raw.githubusercontent.com/osmlab/name-suggestion-index/main/data/brands/shop/'+k+'.json')
    for item in json.loads(raw)['items']:
        tags=item['tags']
        name=tags.get('brand','').strip().upper()
        q=tags.get('brand:wikidata','')
        if re.fullmatch(r'Q[0-9]+',q) and re.fullmatch(r"[A-Z0-9가-힣][A-ZÀ-ÖØ-Þ0-9가-힣 &.'-]{4,34}",name) and sum(c.isalpha() for c in name)>=5:
            if not re.search(r"\b(COTTON|CLOTHING|CLOTHES|POLYESTER|SPORTS|OUTLET|MACHINE|LARGE|STYLE|SIZE|BRAND|BLACK|WHITE|WASH|WATER|CHINA|KOREA|FASHION|MEDIUM|SMALL|WOMEN|SPORT|MADE|DRY|FABRIC|DENIM|LEATHER|JEANS|SHOES|MODEL|COLOR|FRANCE|ITALY|NORMAL|ORIGINAL|DESIGN|DRESS|OTHER|SHIRT|PANTS|KIDS|ACCESSORIES)\b",name):
                sources.setdefault(name,set()).add(q)
excluded=set(json.loads((Path(__file__).parent/'excluded.json').read_text('ascii')))
labels={n:next(iter(v)) for n,v in sorted(sources.items()) if len(v)==1 and hashlib.sha256(n.encode()).hexdigest()[:12] not in excluded}
if not 250<=len(labels)<=3000: raise ValueError('unexpected catalog size')
pkg=json.loads(fetch('si.json','https://registry.npmjs.org/simple-icons/latest'))
version=pkg['version']
if not re.fullmatch(r'\d+\.\d+\.\d+',version): raise ValueError('invalid release')
archive=fetch('si.tgz','https://registry.npmjs.org/simple-icons/-/simple-icons-'+version+'.tgz',16000000)
if 'sha512-'+base64.b64encode(hashlib.sha512(archive).digest()).decode()!=pkg['dist']['integrity']:
    raise ValueError('package verification failed')
tar=tarfile.open(fileobj=io.BytesIO(archive),mode='r:gz')
def read(file):
    member=tar.getmember('package/'+file)
    if not member.isfile() or member.size>2000000: raise ValueError(file)
    return tar.extractfile(member).read()
icons=json.loads(read('data/simple-icons.json'))
def render(slug):
    svg=read('icons/'+slug+'.svg').decode()
    # Rasterize geometry only. Never resolve external references.
    paths=re.findall(r'<path\b[^>]*\sd="([Mm0-9a-zA-Z .,+-]+)"',svg)
    if not paths or sum(map(len,paths))>50000: raise ValueError(slug)
    safe='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">' + ''.join('<path d="'+d+'"/>' for d in paths)+'</svg>'
    return Image.open(io.BytesIO(svg_to_bytes(svg_string=safe,width=192,height=192))).getchannel('A')

core={'mlb': 'MLB', 'nba': 'NBA', 'f1': 'F1', 'ufc': 'UFC', 'nhl': 'NHL', 'garmin': 'Garmin', 'fitbit': 'Fitbit', 'peloton': 'Peloton', 'mclaren': 'McLaren', 'wwe': 'WWE', 'premierleague': 'Premier League', 'redbull': 'Red Bull', 'strava': 'Strava', 'ducati': 'Ducati', 'bmw': 'BMW', 'ferrari': 'Ferrari', 'astonmartin': 'Aston Martin', 'yamahamotorcorporation': 'Yamaha', 'xiaomi': 'Xiaomi', 'huawei': 'Huawei', 'nike': 'Nike', 'adidas': 'Adidas', 'puma': 'Puma', 'newbalance': 'New Balance', 'underarmour': 'Under Armour', 'thenorthface': 'The North Face', 'reebok': 'Reebok', 'fila': 'Fila', 'jordan': 'Jordan', 'burton': 'Burton', 'dior': 'Dior', 'zara': 'Zara', 'uniqlo': 'Uniqlo', 'peakdesign': 'Peak Design', 'caterpillar': 'Caterpillar'}
extra={'anta','handm','hellyhansen','lining','bata','pandora','fifa','ktm','porsche','honda','suzuki','atari','playstation','sega','razer','fortnite','bugatti','maserati','amg','bose'}
blocked={'express','bugatti','comma','jet','delta','globus','roots','castro','dotnet','marko','minimax','veritas','metro','element','pandora','hugo'}
images={}
origins={}
negative=[]
for item in icons:
    slug=item['slug']
    if not re.fullmatch('[a-z0-9_]+',slug): continue
    name=item['title']
    host=urlparse(item['source']).hostname or ''
    eligible=(name.upper() in sources and slug not in blocked and slug==re.sub('[^a-z0-9]','',name.lower()) and host in (slug+'.com','www.'+slug+'.com'))
    if slug in core or slug in extra or eligible:
        if not re.fullmatch(r"[\w &.'-]{2,44}",name): continue
        display=core.get(slug,name)
        images[display]=render(slug)
        origins[display]=[slug,item['source']]
    else: negative.append(slug)
if not set(core.values())<=set(images): raise ValueError('missing core logos')
names=sorted(images)
for brand in ('Anta','Bata','Helly Hansen','H&M','Li-Ning'):
    images[brand].save(cache/(origins[brand][0]+'.png'))
print('Indexed',len(labels),'additional labels and',len(names),'logo classes',flush=True)
rng=np.random.default_rng(20261214)
def mask(im,angle=0,shear=0,aspect=1,threshold=125):
    im=im.crop(im.getbbox())
    w,h=im.size
    im=im.resize((max(2,int(w*aspect)),h))
    canvas=Image.new('L',(400,400))
    canvas.paste(im,(200-im.width//2,200-h//2))
    if shear: canvas=canvas.transform(canvas.size,Image.Transform.AFFINE,(1,shear,-200*shear,0,1,0))
    if angle: canvas=canvas.rotate(angle,resample=Image.Resampling.BILINEAR)
    im=canvas.crop(canvas.getbbox())
    im.thumbnail((28,28),Image.Resampling.LANCZOS)
    out=Image.new('L',(32,32))
    out.paste(im,((32-im.width)//2,(32-im.height)//2))
    return (np.asarray(out)>threshold).astype('f')
def features(m):
    return m.reshape(-1,16,2,16,2).mean((2,4)).reshape(-1,256)
ref=features(np.array([mask(images[n]) for n in names]))
def sample(n,limit):
    x=[]; y=[]
    for i,name in enumerate(names):
        for j in range(n):
            m=mask(images[name],rng.uniform(-limit,limit),rng.uniform(-.13,.13),rng.uniform(.87,1.14),rng.integers(80,170))
            m[rng.random((32,32))<.009]=0
            x.append(m); y.append(i)
    return features(np.array(x)),np.array(y)
rng.shuffle(negative)
neg=[]
for slug in negative[:490]:
    try: neg.append(mask(render(slug)))
    except ValueError: continue
neg=features(np.array(neg))
x,y=sample(52,13)
tx,ty=sample(16,15)
classes=len(names)+1
x=np.vstack([x,neg[:240],ref])
y=np.r_[y,np.full(240,len(names)),np.arange(len(names))]
# Two-layer ReLU classifier, mini-batch gradient descent with momentum.
a=rng.normal(0,.09,(256,80)).astype('f')
b=np.zeros(80,'f')
c=rng.normal(0,.1,(80,classes)).astype('f')
d=np.zeros(classes,'f')
params=[a,b,c,d]
velocity=[np.zeros_like(p) for p in params]
for epoch in range(45):
    order=rng.permutation(len(x))
    for start in range(0,len(x),96):
        ix=order[start:start+96]
        z=x[ix]
        hidden=np.maximum(0,z@a+b)
        logits=hidden@c+d
        grad=np.exp(logits-logits.max(1,keepdims=True))
        grad/=grad.sum(1,keepdims=True)
        grad[np.arange(len(ix)),y[ix]]-=1
        grad/=len(ix)
        dh=(grad@c.T)*(hidden>0)
        for p,v,g in zip(params,velocity,[z.T@dh,dh.sum(0),hidden.T@grad,grad.sum(0)]):
            v*=.85
            v+=g+.0001*p
            p-=v*(.045 if epoch<32 else .012)
def predict(z,weights,templates):
    a,b,c,d=weights
    scores=np.maximum(0,z@a+b)@c+d
    best=scores.argmax(1)
    idx=best.clip(max=len(templates)-1)
    margin=np.diff(np.sort(scores,axis=1)[:,-2:]).ravel()
    sim=2*(z*templates[idx]).sum(1)/((z*z+templates[idx]**2).sum(1)+1e-6)
    return np.where((best<len(templates))&(margin>=2.8)&(sim>=.80),best,-1)
def metrics(weights,templates):
    pred=predict(tx,weights,templates)
    return dict(correct=int(sum(pred==ty)),wrong=int(sum((pred>=0)&(pred!=ty))),total=len(ty),
                falseHits=int(sum(predict(neg[240:],weights,templates)>=0)),unknown=len(neg)-240)
score=metrics(params,ref)
print(score,flush=True)
report={'simpleIcons':version,'metrics':score,'logos':origins,'labels':labels}
(cache/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
if score['correct']<.45*len(ty) or score['wrong']>.01*len(ty) or score['falseHits']>.02*score['unknown'] or score['unknown']<150:
    raise ValueError('candidate failed validation')
def encode(p): return base64.b64encode(p.astype('<f4').tobytes()).decode()
model={'names':names,'weights':[encode(p) for p in params+[ref]],'metrics':score,'version':version}

# Compare to the live classifier on the same inputs before accepting new weights.
live_dir=Path('anywear-models/v2')
if not live_dir.exists() and args.offline: live_dir=Path('../../work/cloud_release')
meta=json.loads(json.loads((live_dir/'latest.json').read_bytes())['payload'])
raw=(live_dir/(meta['sha256']+'.json')).read_bytes()
if hashlib.sha256(raw).hexdigest()!=meta['sha256']: raise ValueError('invalid baseline')
live=json.loads(raw)
prev=live['network']
if not set(prev['names'])<=set(names): raise ValueError('lost classes')
def unpack(net):
    n=len(net['names'])
    return [np.frombuffer(base64.b64decode(value),dtype='<f4').reshape(shape)
            for value,shape in zip(net['weights'],[(256,80),(80,),(80,n+1),(n+1,),(n,256)])]
old=unpack(prev)
old_index=[names.index(n) for n in prev['names']]
shared=np.isin(ty,old_index)
def evaluate(w,ref,idx):
    pred=predict(tx[shared],w,ref)
    result=np.array(idx+[-1])[pred]
    return (int(sum(result==ty[shared])),int(sum((result>=0)&(result!=ty[shared]))),int(sum(predict(neg[240:],w,ref)>=0)))
a0=evaluate(old[:4],old[4],old_index)
a1=evaluate(params,ref,list(range(len(names))))
print('Same-input checks: old vs new',a0,a1)
before=prev['metrics']
if (a1[0]<a0[0] or a1[1]>a0[1] or a1[2]>a0[2]
    or score['correct']/score['total']<before['correct']/before['total']
    or score['wrong']/score['total']>before['wrong']/before['total']
    or score['falseHits']/score['unknown']>before['falseHits']/before['unknown']
    or (len(names)==len(old_index) and a0==a1)):
    print('Keep existing visual classifier')
    model=prev
if len(set(live['labels'])-set(labels))>max(3,len(live['labels'])//100): raise ValueError('Unexpected label loss')
candidate={'network':model,'labels':list(labels)}
if candidate==live: print('UNCHANGED')
else: print('New candidate ready')
# The release runner checks the current signature even on an unchanged run.
encoded=base64.b64encode(json.dumps(candidate,separators=(',',':'),ensure_ascii=True).encode()).decode()
if len(encoded)>450000:raise ValueError('exceeds transport budget')
(cache/'candidate.b64').write_text(encoded,'ascii')
if 'GITHUB_OUTPUT' in os.environ:
    with open(os.environ['GITHUB_OUTPUT'],'a') as out:
        for start in range(0,len(encoded),90000):
            print('chunk'+str(start//90000)+'='+encoded[start:start+90000],file=out)

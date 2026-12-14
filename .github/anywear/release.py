"""Verify data independently on the isolated signing runner. No network calls."""
import base64, hashlib, json, math, os, re, struct, sys
from pathlib import Path
from datetime import datetime, timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat

def check(ok,why):
    if not ok: raise ValueError(why)
def sha(data): return hashlib.sha256(data).hexdigest()
pubbytes=base64.b64decode("sxD9psDqGPvWEx+G+heEhH9igVcHc14aYKuU/DOG9LY=")
pub=Ed25519PublicKey.from_public_bytes(pubbytes)
folder=Path('anywear-models/v2')
manifest=folder/'latest.json'
old=json.loads(manifest.read_bytes())
pub.verify(base64.b64decode(old['signature']),old['payload'].encode('ascii'))
m=json.loads(old['payload'])
check(m['schema']==1 and re.fullmatch('[0-9a-f]{64}',m['sha256']),'metadata')
previous=(folder/(m['sha256']+'.json')).read_bytes()
check(sha(previous)==m['sha256'],'live digest')
live=json.loads(previous)
raw=base64.b64decode(Path(sys.argv[1]).read_bytes().strip(),validate=True)
check(len(raw)<1000000,'length')
obj=json.loads(raw)
check(set(obj)=={'labels','network'},'payload')
net=obj['network']
check(set(net)=={'metrics','version','weights','names'} and re.fullmatch(r'\d+\.\d+\.\d+',net['version']),'schema')
names=net['names']
n=len(names)
check(isinstance(names,list) and n<=256 and len(set(names))==n and set(live['network']['names'])<=set(names),'brands')
check(all(re.fullmatch(r"[\w &.'-]{2,48}",s) for s in names),'class name')
labels=obj['labels']
check(isinstance(labels,list) and 250<=len(labels)<=3000 and len(set(labels))==len(labels),'label count')
check(all(re.fullmatch(r"[A-Z0-9가-힣][A-ZÀ-ÖØ-Þ0-9가-힣 &.'-]{4,34}",s) for s in labels),'label')
check(len(set(live['labels'])-set(labels))<=max(3,len(live['labels'])//100),'label loss')
check(len(net['weights'])==5,'layers')
for encoded,size in zip(net['weights'],[256*80,80,80*(n+1),n+1,256*n]):
    data=base64.b64decode(encoded,validate=True)
    check(len(data)==size*4 and all(math.isfinite(v) and abs(v)<100 for v, in struct.iter_unpack('<f',data)),'weights')
a=net['metrics']; b=live['network']['metrics']
check(set(a)==set(b) and all(type(x)==int and x>=0 for x in a.values()),'metrics')
check(a['total']==16*n and a['correct']+a['wrong']<=a['total'] and 150<=a['unknown']<=250,'samples')
check(a['correct']/a['total']>=b['correct']/b['total'] and a['wrong']/a['total']<=b['wrong']/b['total'] and a['falseHits']/a['unknown']<=b['falseHits']/b['unknown'],'regression')
print('Verified deployed signature and candidate. Classes:',n,'Labels:',len(labels))
secret=os.environ.pop('MODEL_KEY','')
if not secret:
    raise RuntimeError('Cloud model signing is not configured')
key=Ed25519PrivateKey.from_private_bytes(base64.b64decode(secret,validate=True))
check(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)==pubbytes,'wrong key')
# Keep one signed monthly audit of the active model, including on no-change runs.
audit=dict(month=datetime.now(timezone.utc).strftime('%Y-%m'),
           revision=m['revision']+int(obj!=live),
           digest=sha(previous if obj==live else raw),
           classes=n,labels=len(labels),synthetic=a)
body=json.dumps(audit,sort_keys=True,separators=(',',':'))
proof=key.sign(body.encode('ascii'))
pub.verify(proof,body.encode('ascii'))
(folder/'validation.json').write_bytes(json.dumps(dict(payload=body,signature=base64.b64encode(proof).decode()),separators=(',',':')).encode('ascii'))
if obj==live:
    print('Signing ready. UNCHANGED')
    sys.exit()
payload=json.dumps(dict(schema=1,revision=m['revision']+1,sha256=sha(raw),size=len(raw)),separators=(',',':'))
sig=key.sign(payload.encode('ascii'))
pub.verify(sig,payload.encode('ascii'))
(folder/(sha(raw)+'.json')).write_bytes(raw)
manifest.write_bytes(json.dumps(dict(payload=payload,signature=base64.b64encode(sig).decode()),separators=(',',':')).encode('ascii'))
print('Signed release',m['revision']+1,sha(raw))

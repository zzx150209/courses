import concurrent.futures,urllib.request,urllib.parse,re,json,pathlib,time
ROOT=pathlib.Path(__file__).parent;OUT=ROOT/'reference';OUT.mkdir(exist_ok=True)
seen=set();done=[];failed=[]
pending={'index.html','memos.html','exams.html','favorite.html','templates.html','tools.html','404.html','memos/courses.json','memos/lectures.json','solutions/records.json','exams/catalog.json'}
def clean(value,base,kind=None):
 if not isinstance(value,str) or not value or '${' in value or value.startswith(('#','data:','mailto:','javascript:')):return
 u=urllib.parse.urlsplit(urllib.parse.urljoin('https://showball.ac.cn/'+base,value))
 if u.netloc!='showball.ac.cn':return
 p=urllib.parse.unquote(u.path).lstrip('/')
 if not p:p='index.html'
 if p.endswith('/'):p+='index.html'
 if any(x in ['..','.git'] for x in pathlib.PurePosixPath(p).parts) or not re.search(r'\.(html|css|js|json|png|jpg|jpeg|svg|woff2?|ttf|gif|ico|webp|pdf|md)$',p,re.I):return
 return p
def fetch(p):
 for attempt in range(2):
  try:
   req=urllib.request.Request('https://showball.ac.cn/'+urllib.parse.quote(p,safe='/'),headers={'User-Agent':'Showball-site-sync/1.0'})
   with urllib.request.urlopen(req,timeout=20) as r:data=r.read()
   if len(data)>20000000:raise ValueError('asset too large')
   dest=OUT/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
   links=set();suffix=dest.suffix.lower()
   if suffix in ['.html','.css','.js','.json']:
    text=data.decode('utf-8')
    for v in re.findall(r'(?:href|src)=["\']([^"\']+)',text)+re.findall(r'url\(["\']?([^\s)"\']+)',text):
     q=clean(v,p)
     if q:links.add(q)
    if suffix in ['.html','.js']:
     for v in re.findall(r'["\']([^"\'<>\s]+\.(?:json|js|css))["\']',text):
      q=clean(v,p)
      if q:links.add(q)
    if suffix=='.json':
     def walk(x):
      if isinstance(x,dict):
       for k,v in x.items():
        if k in ['href','src','path'] and isinstance(v,str):
         base='index.html' if k=='href' else p
         q=clean(v,base)
         if q:links.add(q)
        else:walk(v)
      elif isinstance(x,list):
       for v in x:walk(v)
     walk(json.loads(text))
   return p,links,None
  except Exception as e:
   if attempt: return p,set(),str(e)
 return p,set(),'failed'
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
 while pending:
  batch=sorted(pending-seen);pending=set()
  if not batch:break
  seen.update(batch)
  if len(seen)>2500:raise RuntimeError('resource limit')
  for p,links,error in pool.map(fetch,batch):
   if error:failed.append({'path':p,'error':error})
   else:done.append(p);pending.update(links-seen)
  print('Downloaded',len(done),'failed',len(failed),'pending',len(pending),flush=True)
(ROOT/'source-manifest.json').write_text(json.dumps({'source':'https://showball.ac.cn/','files':done,'failed':failed},ensure_ascii=False,indent=2))
print('FINISHED',len(done),len(failed),flush=True)

# Copy only successfully downloaded public assets; keep custom domain and existing content.
import shutil,subprocess
repo=ROOT.parents[1]
for required in ['index.html','memos.html','exams.html','favorite.html','templates.html','tools.html','assets/theme.css','assets/app.js','exams/catalog.json']:
 if required not in done:raise RuntimeError('Required asset missing: '+required)
assert (repo/'CNAME').read_text().strip()=='laoyang.bbroot.com'
for name in done:
 dest=repo/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(OUT/name,dest)
(repo/'reference-sync-report.json').write_text(json.dumps({'source':'https://showball.ac.cn/','files':len(done),'unavailable':failed},ensure_ascii=False,indent=2))
subprocess.run(['git','add','--']+done+['reference-sync-report.json'],cwd=repo,check=True)

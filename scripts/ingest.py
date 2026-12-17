"""Windows batch importer. Only Zotero Desktop's authenticated local API writes data."""
import argparse, ctypes, difflib, hashlib, html, ipaddress, json, logging, os, re
import shutil, socket, sys, tempfile, time, unicodedata, warnings, webbrowser
from collections import Counter
from io import BytesIO
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit
from urllib.request import url2pathname
import requests
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / 'config.json').read_text(encoding='utf-8-sig'))
local_config = ROOT / 'config.local.json'
if local_config.is_file():
    CFG.update(json.loads(local_config.read_text(encoding='utf-8-sig')))
STATE = Path(os.environ['LOCALAPPDATA']) / 'literature-to-zotero'
API = 'http://127.0.0.1:23119/api/'
USER = 'users/0/'
MISSING = 'PDF Missing'
logging.disable(logging.WARNING)
warnings.filterwarnings('ignore')
http = requests.Session()
http.headers['User-Agent'] = 'literature-to-zotero/1.0' + (' (mailto:'+CFG['email']+')' if CFG['email'] else '')
DOI = re.compile(r'10\.\d{4,9}/[^\s<>"?#]+', re.I)
ARX = re.compile(r'(?:arxiv:|arxiv\.org/(?:abs|pdf)/|^)(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+/\d{7})(?:\.pdf)?$', re.I)

class Issue(Exception):
    pass

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKC', s or '').casefold() if c.isalnum())

def clean(s):
    return ' '.join(html.unescape(re.sub('<[^>]+>', ' ', s or '')).split())

def doi(s):
    m = DOI.search(unquote(s or ''))
    return m[0].lower().rstrip('.,;') if m else ''

def error(e):
    if isinstance(e, Issue):
        return str(e)
    if isinstance(e, requests.HTTPError):
        return f'{urlsplit(e.response.url).hostname} HTTP {e.response.status_code}'
    return type(e).__name__

def public(url):
    u = urlsplit(url)
    if u.scheme not in ('http','https') or u.username or not u.hostname or u.port not in (None,80,443):
        raise Issue('URL 不受支持')
    if any(not ipaddress.ip_address(x[4][0]).is_global for x in socket.getaddrinfo(u.hostname, 443)):
        raise Issue('非公网地址')
    return url

def fetch(url, params=None):
    # Bound redirects, response size and time. Never send Zotero credentials here.
    start = time.monotonic()
    for _ in range(6):
        with http.get(public(url), params=params, stream=True, allow_redirects=False,
                      timeout=(6, CFG['timeout'])) as r:
            if r.is_redirect:
                url, params = urljoin(r.url, r.headers['Location']), None
                continue
            r.raise_for_status()
            buf = bytearray()
            for b in r.iter_content(65536):
                buf.extend(b)
                if len(buf)>CFG['pdf_max_mb']*1048576 or time.monotonic()-start>60:
                    raise Issue('响应过大或超时')
            return bytes(buf), r.url
    raise Issue('重定向过多')

class Citation(HTMLParser):
    def __init__(self, data):
        super().__init__()
        self.fields = {}
        self.feed(data[:2000000].decode('utf8','ignore'))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag=='meta' and a.get('content'):
            self.fields[(a.get('name') or a.get('property') or '').lower()] = a['content']

def authors(names):
    out = []
    for a in names:
        if isinstance(a, str):
            first, _, last = a.rpartition(' ')
            a = {'given':first,'family':last}
        if a.get('family'):
            out.append(dict(creatorType='author', firstName=a.get('given',''), lastName=a['family']))
        elif a.get('name'):
            out.append(dict(creatorType='author', name=a['name']))
    return out

def cross(x):
    first = lambda k: (x.get(k) or [''])[0]
    date = (x.get('published') or x.get('issued') or {}).get('date-parts',[[]])[0]
    url = x.get('resource',{}).get('primary',{}).get('URL') or x.get('URL')
    links = [a['URL'] for a in x.get('link',[]) if 'pdf' in a.get('content-type','') or '.pdf' in a['URL']]
    title = clean(first('title'))
    sub = clean(first('subtitle'))
    if sub and not norm(title).endswith(norm(sub)):
        title += ': '+sub
    m = dict(title=title, DOI=doi(x.get('DOI')), creators=authors(x.get('author',[])),
             date='-'.join(str(a).zfill(2) for a in date if a), publicationTitle=clean(first('container-title')),
             volume=x.get('volume'), issue=x.get('issue'), pages=x.get('page') or x.get('article-number'),
             abstractNote=clean(x.get('abstract')), url=url, ISSN=first('ISSN'))
    return pack(m, links, 'Crossref', x.get('article-number'))

def alex(d='', title=''):
    params = {} if d else {'filter':'title.search:'+title,'per_page':5}
    if os.getenv('OPENALEX_API_KEY'):
        params['api_key'] = os.environ['OPENALEX_API_KEY']
    url = 'https://api.openalex.org/works'+('/https://doi.org/'+quote(d,safe='/') if d else '')
    x = json.loads(fetch(url,params)[0])
    return [x] if d else x.get('results',[])

def oa_links(x):
    return [a['pdf_url'] for a in x.get('locations',[]) if a.get('pdf_url')]

def openalex(x):
    loc, b = x.get('primary_location') or {}, x.get('biblio') or {}
    inv = x.get('abstract_inverted_index') or {}
    abstract = ' '.join(w for i,w in sorted((i,w) for w,ps in inv.items() for i in ps))
    pg = '-'.join(dict.fromkeys(p for p in (b.get('first_page'),b.get('last_page')) if p))
    m = dict(title=x.get('title'), DOI=doi(x.get('doi')), date=x.get('publication_date'),
             creators=authors([a['author']['display_name'] for a in x.get('authorships',[]) if a['author'].get('display_name')]),
             volume=b.get('volume'), issue=b.get('issue'), pages=pg, abstractNote=abstract,
             publicationTitle=(loc.get('source') or {}).get('display_name'), url=loc.get('landing_page_url') or x.get('doi'))
    return pack(m,oa_links(x),'OpenAlex')

def pack(m, links, source, number=None):
    if not m.get('title'):
        raise Issue('缺少标题')
    m['itemType'] = 'journalArticle'
    if number:
        m['extra'] = 'Article Number: '+str(number)
    return dict(meta={k:v for k,v in m.items() if v}, links=links, source=source)

def arxiv(a):
    import xml.etree.ElementTree as ET
    data = fetch('https://export.arxiv.org/api/query', {'id_list':a})[0]
    x = ET.fromstring(data).find('{*}entry')
    if x is None or a.lower() not in x.findtext('{*}id','').lower():
        raise Issue('arXiv 编号待确认')
    m = dict(title=clean(x.findtext('{*}title')), DOI=doi(x.findtext('{*}doi')),
             creators=authors([n.text for n in x.findall('{*}author/{*}name')]),
             date=x.findtext('{*}published','')[:10], abstractNote=clean(x.findtext('{*}summary')),
             url='https://arxiv.org/abs/'+a, publicationTitle='arXiv')
    return pack(m,['https://arxiv.org/pdf/'+a],'arXiv')

def metadata(row):
    q = row['input']
    a = ARX.search(q)
    if a:
        return arxiv(a[1])
    d, extra = doi(q), []
    if d and q.startswith(('https://','http://')):
        d = re.sub(r'/(?:pdf|full|abstract|epdf|metrics|references)/?$','',d).rstrip('/')
        if d.endswith('.pdf'):
            extra.append(q)
            d = d[:-4]
    if q.startswith(('https://','http://')) and not d:
        data, url = fetch(q)
        f = {} if data.startswith(b'%PDF-') else Citation(data).fields
        d = doi(url) or doi(f.get('citation_doi') or f.get('dc.identifier'))
        q = f.get('citation_title') or f.get('og:title')
        if data.startswith(b'%PDF-'):
            ids = {doi(i) for i in DOI.findall(PdfReader(BytesIO(data)).pages[0].extract_text()[:3000])}
            if len(ids)==1:
                d = ids.pop()
                extra.append(url)
        if f.get('citation_pdf_url'):
            extra.append(urljoin(url,f['citation_pdf_url']))
        if not d and not q:
            raise Issue('页面无可识别元数据，请提供 DOI 或标题')
    candidates = {}
    for source in ('Crossref','OpenAlex'):
        try:
            if source=='Crossref':
                path = 'https://api.crossref.org/works'
                x = json.loads(fetch(path+'/'+quote(d,safe='') if d else path,
                                     None if d else {'query.title':q,'rows':5})[0])['message']
                results = map(cross,[x] if d else x['items'])
            else:
                results = map(openalex, alex(d,q))
            for item in results:
                m = item['meta']
                if d:
                    if m.get('DOI')==d:
                        item['links'] += extra
                        return item
                    continue
                score = difflib.SequenceMatcher(None,norm(q),norm(m['title']),autojunk=False).ratio()
                k = m.get('DOI') or (m['title'],m.get('date'))
                candidates.setdefault(k,(score,item))
        except Exception as e:
            row['events'].append(source+' '+error(e))
        ranked = sorted(candidates.values(), key=lambda x:-x[0])
        if ranked and ranked[0][0]>=0.96 and (len(ranked)==1 or ranked[0][0]-ranked[1][0]>=0.04):
            best = ranked[0][1]
            best['links'] += extra
            return best
        if len(ranked)>1 and ranked[1][0]==1:
            break
    row['candidates'] = [i['meta'].get('DOI',i['meta']['title']) for _,i in ranked[:4]]
    raise Issue('元数据待确认，请提供准确 DOI 或检查网络')


def protect(data, decode=False):
    """Windows DPAPI, bound to this Windows user. Only for 'Always Allow'."""
    class Blob(ctypes.Structure):
        _fields_ = [('size',ctypes.c_uint32),('ptr',ctypes.c_void_p)]
    buf = ctypes.create_string_buffer(data)
    src, dst = Blob(len(data),ctypes.addressof(buf)), Blob()
    fn = getattr(ctypes.windll.crypt32, 'CryptUnprotectData' if decode else 'CryptProtectData')
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dst)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(dst.ptr,dst.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.ptr))

class Zotero:
    def __init__(self):
        self.s = requests.Session()
        self.s.trust_env = False
        self.key = self.block = self.off = self.version = ''
        try:
            r = self.call('')
            self.version = r.headers['X-Zotero-Version']
            sid = r.headers.get('Zotero-Server-ID','')
            if not sid or int(self.version.split('.')[0])<10:
                self.block = '需 Zotero 10 本地写入接口'
                return
            self.s.headers['Zotero-Server-ID'] = sid
            self.sid = sid
            self.cache = STATE / (hashlib.sha256(sid.encode()).hexdigest()[:16]+'.bin')
            if self.cache.exists():
                try:
                    self.key = protect(self.cache.read_bytes(),True).decode()
                except OSError:
                    pass
        except Exception:
            self.off = '请启动 Zotero 并在高级设置开启本地 API'

    def call(self, path, method='GET', **kw):
        r = self.s.request(method, API+path, allow_redirects=False,
                           timeout=(3,150 if path=='local/authorize' else 18), **kw)
        r.raise_for_status()
        return r

    def get(self, path, **params):
        if self.off:
            raise Issue(self.off)
        r = self.call(USER+path,params=params)
        x = r.json()
        if isinstance(x,list) and len(x)<int(r.headers.get('Total-Results',len(x))):
            raise Issue('匹配结果过多，需人工确认')
        return x

    def write(self, path, obj, version=None):
        if self.block or self.off:
            raise Issue(self.block or self.off)
        for attempt in range(2):
            if not self.key:
                self.block = '请在 Zotero 授权写入后 resume'
                try:
                    auth = self.call('local/authorize','POST',json={'appName':'literature-to-zotero'}).json()
                except requests.RequestException:
                    raise Issue(self.block)
                self.key = auth['key']
                self.once = not auth['remember']
                if not self.once:
                    self.cache.write_bytes(protect(self.key.encode()))
                self.block = ''
            h = {'Zotero-API-Key':self.key}
            if getattr(self,'once',False):
                self.key = ''
            if version is not None:
                h['If-Unmodified-Since-Version'] = str(version)
            try:
                r = self.call(USER+path,'PATCH' if version is not None else 'POST', headers=h,json=obj)
            except requests.HTTPError as e:
                if e.response.status_code==401 and not attempt:
                    self.key = ''
                    continue
                raise
            if version is None:
                result = r.json()
                if result.get('failed'):
                    raise Issue('Zotero 写入失败 '+str(result['failed']['0'].get('message',''))[:160])
                return result['successful']['0']['key']
            return

    def find(self,m):
        d,t = m.get('DOI'),m['title']
        for q in dict.fromkeys([d,t]):
            if not q:
                continue
            rows = self.get('items/top',q=q,qmode='fields' if q==d else 'titleCreatorYear',limit=100)
            matches = []
            for r in rows:
                a = r['data']
                if a['itemType'] in ('attachment','note','annotation'):
                    continue
                old = doi(a.get('DOI')) or doi(a.get('extra'))
                if d and old==d:
                    matches.append(r)
                elif norm(a.get('title'))==norm(t):
                    if d and old and d!=old:
                        raise Issue('同名论文 DOI 冲突，待确认')
                    matches.append(r)
            if len(matches)>1:
                raise Issue('库内多条匹配，待确认')
            if matches:
                return matches[0]

    def collection(self,name):
        if not name:
            return None
        if name.startswith('key:'):
            return self.get('collections/'+name[4:])['key']
        rows = [x['key'] for x in self.get('collections',q=name,limit=100) if x['data']['name']==name]
        if len(rows)!=1:
            raise Issue('Collection 不存在或重名，请先创建或指定 key:XXXXXXXX')
        return rows[0]

    def path(self,k):
        u = urlsplit(self.call(USER+'items/'+k+'/file/view/url').text.strip())
        if u.scheme!='file' or u.netloc:
            raise Issue('无法解析本地文件路径')
        return Path(url2pathname(u.path))

    def files(self,k):
        for x in self.get('items/'+k+'/children',itemType='attachment',limit=100):
            a = x['data']
            if a.get('linkMode')=='linked_url':
                continue
            if a.get('contentType')=='application/pdf' or str(a.get('path') or a.get('filename')).lower().endswith('.pdf'):
                p = self.path(x['key'])
                if valid(p):
                    yield p,x['key'],a['linkMode']

    def save(self,row,parent,col,p,existing):
        tags = parent['data'].get('tags',[]) if parent else []
        updated = [t for t in tags if t['tag']!=MISSING]
        if not p and not existing:
            updated.append({'tag':MISSING})
        if not parent:
            obj = dict(row['meta'],tags=updated,collections=[col] if col else [])
            row['key'] = self.write('items',[obj])
            parent = self.get('items/'+row['key'])
        key = row['key']
        if p and not existing:
            obj = dict(itemType='attachment', parentItem=key, linkMode='linked_file',
                       path=str(p),contentType='application/pdf',title='PDF')
            if not row.get('attachment'):
                row['attachment'] = self.write('items',[obj])
            ak = row['attachment']
            a = self.get('items/'+ak)['data']
            if a.get('linkMode')!='linked_file' or a.get('parentItem')!=key or not self.path(ak).samefile(p):
                raise Issue('链接附件路径未通过验证')
            row['verified'] = True
            parent = self.get('items/'+key)
        changes = {}
        cols = parent['data'].get('collections',[])
        if col and col not in cols:
            changes['collections'] = cols+[col]
        if updated!=parent['data'].get('tags',[]):
            changes['tags'] = updated
        if changes:
            self.write('items/'+key,changes,parent['version'])
            check = self.get('items/'+key)['data']
            if (col and col not in check['collections']) or (MISSING in [t['tag'] for t in check['tags']])!=bool(not p and not existing):
                raise Issue('Collection 或标签待核对')


def valid(p,m=None):
    try:
        if not p.is_file() or not 500 < p.stat().st_size <= CFG['pdf_max_mb']*1048576:
            return False
        with p.open('rb') as f:
            if not f.read(8).startswith(b'%PDF-'):
                return False
            f.seek(max(0,p.stat().st_size-4096))
            if b'%%EOF' not in f.read():
                return False
            f.seek(0)
            reader = PdfReader(f)
            if reader.is_encrypted or not len(reader.pages):
                return False
            if m is None:
                return True
            first = reader.pages[0].extract_text()[:6000]
            d,t = m.get('DOI'),norm(m['title'])
            if d and re.search(re.escape(d)+r'(?![\w./-])',first,re.I):
                return True
            return len(t)>=9 and t in norm(first)
    except Exception:
        return False

def stem(m):
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', ' ',m['title'])
    s = ' '.join(s.split()).strip(' .') or 'paper'
    if re.match(r'^(?:CON|PRN|AUX|NUL|COM\d|LPT\d)(?:\.|$)',s,re.I):
        s = '_'+s
    return s

def target(folder,m):
    n = 230-len(str(folder).encode('utf-16-le'))//2
    if n<12:
        raise Issue('保存目录路径过长')
    s = stem(m).encode('utf-16-le')[:n*2].decode('utf-16-le','ignore').rstrip(' .')
    return folder/(s+'.pdf')

def place(src,dest):
    for i in range(1000):
        p = dest if not i else dest.with_name(f'{dest.stem} ({i}).pdf')
        if p.exists():
            if p.is_file() and p.stat().st_size==src.stat().st_size and hashlib.sha256(p.read_bytes()).digest()==hashlib.sha256(src.read_bytes()).digest():
                return p
            continue
        with tempfile.NamedTemporaryFile(dir=p.parent,delete=False,suffix='.part') as f:
            tmp = Path(f.name)
        try:
            shutil.copyfile(src,tmp)
            if not valid(tmp):
                raise Issue('复制后 PDF 无效')
            tmp.rename(p)  # On Windows this fails if the destination appeared concurrently.
            return p
        except FileExistsError:
            continue
        finally:
            tmp.unlink(missing_ok=True)
    raise Issue('同名文件过多')

def sources(row):
    m = row['meta']
    d,url = m.get('DOI'),m.get('url')
    if d and CFG['email']:
        try:
            x = json.loads(fetch('https://api.unpaywall.org/v2/'+quote(d,safe='/'),{'email':CFG['email']})[0])
            yield from [a['url_for_pdf'] for a in x.get('oa_locations',[]) if a.get('url_for_pdf')][:3]
        except Exception as e:
            row['events'].append('Unpaywall '+error(e))
    if row['source']!='Crossref':
        yield from row['links'][:4]
    if d and row['source']=='Crossref':
        try:
            yield from oa_links(alex(d)[0])[:4]
        except Exception as e:
            row['events'].append('OpenAlex OA '+error(e))
    if url:
        yield url
    yield from row['links'][:3]

def download(row,dest):
    seen = set()
    def attempt(url,follow=True):
        if not url or url in seen or len(seen)>=8:
            return
        seen.add(url)
        host = urlsplit(url).hostname or ''
        try:
            b, final = fetch(url)
            if b.startswith(b'%PDF-'):
                with tempfile.TemporaryDirectory() as tmp:
                    src = Path(tmp)/'paper.pdf'
                    src.write_bytes(b)
                    if valid(src,row['meta']):
                        return place(src,dest)
                    row['events'].append(host+' PDF 身份或格式待确认')
            elif follow:
                fields = Citation(b).fields
                link = fields.get('citation_pdf_url')
                if link:
                    return attempt(urljoin(final,link),False)
        except Exception as e:
            row['events'].append(host+' '+error(e))
    for url in sources(row):
        found = attempt(url)
        if found:
            return found

def process(row,z,folder,collection,manual,retry,extra=False):
    row['events'] = []
    row.pop('error',None)
    if 'meta' not in row:
        row.update(metadata(row))
    m = row['meta']
    dest = target(folder,m)
    parent = existing = problem = None
    try:
        if row.get('key') and row.get('server')!=getattr(z,'sid',None):
            raise Issue(z.off or 'Zotero 数据库已变化，请核对')
        parent = z.get('items/'+row['key']) if row.get('key') else z.find(m)
        row['server'] = getattr(z,'sid',None)
        if parent:
            row['key'] = parent['key']
            files = list(z.files(row['key']))
            existing = next((x for x in files if x[0].parent==folder and x[2]=='linked_file'),
                            files[0] if files else None)
    except Exception as e:
        problem = e
    p = None
    for src in dict.fromkeys([Path(row.get('pdf') or dest),dest]):
        if valid(src,m):
            p = src
            break
    if not p and not existing:
        # Only inspect plausible local names, never crawl the drive.
        tokens = [norm(dest.stem), norm(m.get('DOI'))]
        for f in folder.glob('*.pdf'):
            if any(t and t in norm(f.stem) for t in tokens) and valid(f,m):
                p = f
                break
    if existing:
        original,ak,mode = existing
        row.update(existing_file=str(original),attachment=ak,mode=mode)
        if original.parent==folder:
            p = original
        else:
            p = place(original,dest)
        if extra and (original!=p or mode!='linked_file'):
            existing = None
            row.pop('attachment',None)
    if not p and manual:
        for f in manual:
            if valid(f,m):
                p = place(f,dest)
                break
    if not p and not existing and retry:
        p = download(row,dest)
    if p:
        row['pdf'] = str(p)
    else:
        row.pop('pdf',None)
    if problem:
        raise problem
    col = z.collection(collection)
    z.save(row,parent,col,p,existing)
    row['status'] = 'existing' if existing else 'ok' if p else 'missing'

def directory(s):
    path = Path(s).expanduser()
    if path.parts and path.parts[0].lower() in ('onedrive','onedrive:'):
        root = CFG.get('onedrive') or os.getenv('OneDrive') or os.getenv('OneDriveCommercial') or os.getenv('OneDriveConsumer')
        if not root:
            raise Issue('Set onedrive in config.local.json or use an absolute path.')
        base = Path(root).expanduser().resolve()
        path = base.joinpath(*path.parts[1:]).resolve()
        if not path.is_relative_to(base) or not base.is_dir():
            raise Issue('请核对 OneDrive 根目录')
    return path.resolve()

def browser(rows,mode):
    links = list(dict.fromkeys(r['meta'].get('url') or CFG['library_url'] for r in rows))
    links = [url for url in links if url]
    if not links:
        return
    if mode=='playwright':
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                c = pw.chromium.launch_persistent_context(str(STATE/'browser'),channel='msedge',headless=False)
                try:
                    for url in links[:5]:
                        page = c.new_page()
                        page.on('download',lambda d: d.save_as(str(STATE/(os.urandom(8).hex()+'.pdf'))))
                        page.goto(public(url),wait_until='commit',timeout=15000)
                    print('请手动下载并关闭辅助浏览器，再运行 resume --from "'+str(STATE)+'"')
                    c.wait_for_event('close',timeout=600000)
                finally:
                    c.close()
            return
        except Exception:
            print('辅助会话不可用或已结束，请用普通浏览器下载。')
    for u in links[:5]:
        try:
            webbrowser.open_new_tab(public(u))
        except Exception:
            if CFG.get('library_url'):
                webbrowser.open_new_tab(public(CFG['library_url']))


def main():
    ap = argparse.ArgumentParser(description='Import papers into Zotero Desktop and link local PDFs on Windows.')
    ap.add_argument('action',nargs='?',choices=['resume','run'],default='run')
    group = ap.add_mutually_exclusive_group()
    group.add_argument('--titles',nargs='+')
    group.add_argument('--input-file',type=Path)
    ap.add_argument('--output-dir', help='required for a new batch, relative to the current folder or absolute')
    ap.add_argument('--collection', help='existing personal collection name or key:XXXXXXXX')
    ap.add_argument('--from',dest='source',type=Path,help='scan this folder for downloaded PDFs during resume')
    ap.add_argument('--extra-link',action='store_true',help='explicitly link a second copy')
    ap.add_argument('--job',help='task ID for resume')
    ap.add_argument('--browser',choices=['default','playwright'])
    a = ap.parse_args()
    STATE.mkdir(parents=True,exist_ok=True)
    resume = a.action=='resume'
    if resume:
        if a.output_dir or a.titles or a.input_file:
            ap.error('resume 自动使用原任务目录和列表')
        jobs = sorted(STATE.glob('job-*.json'),reverse=True)
        if a.job:
            jobs = [j for j in jobs if j.stem==a.job]
        if not jobs:
            raise Issue('无任务记录')
        path = jobs[0]
        job = json.loads(path.read_text(encoding='utf8'))
        if a.collection:
            job['collection'] = a.collection
    else:
        if not a.output_dir or not (a.titles or a.input_file) or a.job or a.source:
            ap.error('请提供 --output-dir 及 --titles 或 --input-file')
        lines = a.titles or a.input_file.read_text(encoding='utf-8-sig').splitlines()
        inputs = dict.fromkeys(t.strip() for t in lines if t.strip())
        if not inputs:
            raise Issue('列表为空')
        job = dict(extra_link=a.extra_link,output_dir=str(directory(a.output_dir)),collection=a.collection,
                   rows=[dict(input=q,status='pending') for q in inputs])
        path = STATE/('job-'+time.strftime('%Y%m%d-%H%M%S')+'-'+os.urandom(3).hex()+'.json')
    folder = Path(job['output_dir'])
    folder.mkdir(exist_ok=True,parents=True)
    if a.source and not a.source.is_dir():
        raise Issue('找不到恢复目录')
    manual = sorted(a.source.glob('*.pdf'),key=lambda f:f.stat().st_mtime,reverse=True) if a.source else []
    z = Zotero()
    job['zotero'] = z.version or z.off
    rows = job['rows']
    for row in rows:
        if row['status'] in ('ok','existing'):
            continue
        try:
            process(row,z,folder,job['collection'],manual,not a.source,a.extra_link or job.get('extra_link'))
        except Exception as e:
            row.update(status='pending',error=error(e))
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(job,ensure_ascii=False,indent=2),encoding='utf8')
        tmp.replace(path)
    n = Counter(r['status'] for r in rows)
    missing = [r for r in rows if 'meta' in r and not r.get('pdf') and not r.get('existing_file')]
    print(f"成功 {n['ok']}，已存在 {n['existing']}，缺少 PDF {len(missing)}，待处理 {n['pending']}")
    for reason,count in Counter(r['error'] for r in rows if r.get('error')).items():
        print(f'{reason} × {count}')
    if missing or n['pending']:
        print(f'任务 {path.stem}，记录在 {STATE}')
        if missing:
            print('未取得可验证 PDF。请手动下载后 resume --from 文件夹，或连接校园网/VPN 后 resume。')
            if a.browser or not resume:
                browser(missing,a.browser)
        if any(r.get('pdf') and r['status']=='pending' for r in rows):
            print('待关联。解决授权后 resume，或在 Zotero 父条目右键 → 添加附件 → 添加文件链接，选择已保存的 PDF。')
        return 1
    return 0

if __name__=='__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        sys.exit(error(exc))

"""Private iPhone media saver. Parser core: ucmao/media-parser (MIT)."""
import hashlib, hmac, html, json, os, re, secrets, sys, threading, time
from pathlib import Path
from urllib.parse import urlsplit, urljoin
from fastapi import FastAPI, Header, HTTPException, Body
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from curl_cffi import requests as cr
from PIL import Image, ImageOps

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / 'parser-core'))
from src.parsers.douyin_parser import DouyinParser

CONFIG = json.loads((ROOT / 'config.json').read_text())
KEY = CONFIG['key']
BASE = CONFIG['base'].rstrip('/')
CACHE = ROOT / 'cache'
CACHE.mkdir(exist_ok=True)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
LOCK = threading.BoundedSemaphore(2)
IOS_UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1'
PAGE_HOSTS = ('douyin.com', 'iesdouyin.com', 'xhslink.cn', 'xhslink.com', 'xiaohongshu.com')
MEDIA_HOSTS = ('xhscdn.com', 'xhsimg.com', 'douyinvod.com', 'douyincdn.com', 'douyinpic.com', 'byteimg.com', 'ibytedtos.com', 'bytedance.com', 'snssdk.com', 'amemv.com', 'pstatp.com', 'ixigua.com', 'iesdouyin.com', 'douyin.com', 'bytednsdoc.com', 'bytecdn.cn', 'bytedance.net')

def allowed(url, domains):
    p = urlsplit(url)
    return p.scheme in ('http', 'https') and not p.username and not p.password and p.port in (None, 80, 443) and any((p.hostname or '').lower() == d or (p.hostname or '').lower().endswith('.' + d) for d in domains)

def fetch(url, domains, *, stream=False, mobile=True):
    # Validate every redirect before following it. No login cookies are forwarded.
    s = cr.Session(impersonate='chrome')
    for _ in range(7):
        if not allowed(url, domains):
            s.close()
            raise ValueError('平台返回了不受支持的媒体域名')
        r = s.get(url, headers={'User-Agent':IOS_UA if mobile else 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36'}, allow_redirects=False, timeout=45 if stream else 15, stream=stream)
        if r.status_code in (301,302,303,307,308):
            url = urljoin(url, r.headers.get('Location',''))
            r.close()
            continue
        r.raise_for_status()
        return r, s
    s.close()
    raise ValueError('分享链接跳转次数过多')

def state_from_page(text):
    m = re.search(r'window\.__INITIAL_STATE__\s*=\s*', text)
    if not m:
        return {}
    raw = text[m.end():].split('</script>')[0].strip().rstrip(';')
    raw = re.sub(r'\bundefined\b', 'null', raw)
    return json.JSONDecoder().raw_decode(raw)[0]

def xhs(text_url):
    r, s = fetch(text_url, PAGE_HOSTS)
    try:
        state = state_from_page(r.text)
        note = state.get('noteData',{}).get('data',{}).get('noteData',{})
        if not note:
            for v in state.get('note',{}).get('noteDetailMap',{}).values():
                if v.get('note'):
                    note = v['note']; break
    finally:
        r.close(); s.close()
    if not note:
        raise ValueError('小红书未返回笔记数据。请重新复制分享口令；笔记可能已删除、私密或被平台风控。')
    entries = []
    if note.get('type') == 'video':
        v = note.get('video') or {}
        key = (v.get('consumer') or {}).get('originVideoKey')
        if not key:
            raise ValueError('没有找到无水印原视频，已停止，避免保存带水印的网页预览。')
        entries.append({'kind':'video','sources':[f'https://sns-video-bd.xhscdn.com/{key}',f'https://sns-video-qc.xhscdn.com/{key}']})
    else:
        for im in note.get('imageList',[]):
            fid = im.get('fileId')
            if fid:
                entries.append({'kind':'image','sources':[f'https://sns-img-bd.xhscdn.com/{fid}',f'https://sns-img-qc.xhscdn.com/{fid}']})
            else:
                u = im.get('urlDefault') or im.get('url')
                if u:
                    entries.append({'kind':'image','sources':[u.split('!')[0]]})
    return '小红书',note.get('title') or note.get('desc',''),entries

def douyin(url):
    r, s = fetch(url, PAGE_HOSTS)
    real = str(r.url)
    r.close(); s.close()
    m = re.search(r'/(video|note|slides)/(\d+)',real)
    if not m:
        raise ValueError('无法识别抖音作品，请复制作品分享链接而不是账号主页。')
    kind = 'note' if m[1] in ('note','slides') else 'video'
    p = DouyinParser(f'https://www.iesdouyin.com/share/{kind}/{m[2]}/')
    try:
        detail = (p.data or {}).get('aweme_detail') or {}
        entries = []
        imgs = detail.get('images') or detail.get('image_list') or []
        if imgs:
            for im in imgs:
                sources = im.get('url_list') or []
                if sources:
                    entries.append({'kind':'image','sources':sources})
        else:
            v = p.get_real_video_url()
            if v:
                alternatives=(detail.get('video') or {}).get('play_addr',{}).get('url_list',[])
                entries.append({'kind':'video','sources':list(dict.fromkeys([v.replace('/playwm/','/play/')]+[u.replace('/playwm/','/play/') for u in alternatives]))})
        if not entries:
            raise ValueError('抖音未返回媒体。请重新复制分享口令；作品可能已删除、私密或被平台风控。')
        return '抖音',p.get_title_content() or '',entries
    finally:
        p.session.close()

def check_key(key):
    if not hmac.compare_digest(key or '', KEY):
        raise HTTPException(401,'配置码不正确，请重新设置快捷指令中的配置码')

def signature(job, index, expires):
    return hmac.new(KEY.encode(), f'{job}:{index}:{expires}'.encode(), hashlib.sha256).hexdigest()

def cleanup():
    # Only task-generated cache files; retain for one hour.
    for folder in CACHE.iterdir():
        if folder.is_dir() and re.fullmatch('[a-f0-9]{32}', folder.name) and time.time()-folder.stat().st_mtime>3600:
            for f in folder.iterdir():
                if f.is_file(): f.unlink()
            folder.rmdir()

@app.get('/health')
def health():
    return {'ok':True,'service':'media-saver','version':'1.0'}

@app.get('/parse')
def parse(text: str='', x_api_key: str=Header(default='')):
    try:
        check_key(x_api_key)
        if len(text)>12000: raise ValueError('口令过长')
        urls = re.findall(r'https?://[^\s<>"\u3000]+',text)
        url = next((u.rstrip('，。；）)、') for u in urls if allowed(u.rstrip('，。；）)、'),PAGE_HOSTS)),None)
        if not url:
            if not text.strip():
                raise ValueError('没有读取到剪贴板文字。请允许快捷指令粘贴，然后重新复制分享口令。')
            if text.strip()==KEY:
                raise ValueError('读到的是安装配置码。请回到抖音或小红书，重新复制作品分享口令后运行。')
            raise ValueError('已读到文字，但没有识别到分享链接。收到的文字开头：'+text[:100])
        with LOCK:
            cleanup()
            platform,title,entries = xhs(url) if allowed(url,('xhslink.cn','xhslink.com','xiaohongshu.com')) else douyin(url)
        if not entries: raise ValueError('没有找到可下载的媒体')
        if len(entries)>50: raise ValueError('单条笔记超过50项媒体')
        for entry in entries:
            entry['sources'] = [u.replace('http://','https://',1) for u in entry['sources'] if allowed(u,MEDIA_HOSTS)]
            if not entry['sources']: raise ValueError('媒体域名尚未支持，请联系维护者')
        job=secrets.token_hex(16)
        folder=CACHE/job; folder.mkdir()
        expires=int(time.time())+3600
        (folder/'manifest.json').write_text(json.dumps({'entries':entries,'expires':expires,'title':title},ensure_ascii=False))
        items=[]
        for i,item in enumerate(entries):
            ext='mp4' if item['kind']=='video' else 'jpg'
            items.append(f'{BASE}/file/{job}/{i}/media-{i+1:02}.{ext}?expires={expires}&sig={signature(job,i,expires)}')
        return {'ok':True,'platform':platform,'title':title,'count':len(items),'items':items,'error':''}
    except HTTPException as e:
        return {'ok':False,'items':[],'error':e.detail}
    except ValueError as e:
        return {'ok':False,'items':[],'error':str(e)}
    except Exception:
        return {'ok':False,'items':[],'error':'解析请求暂时失败，请稍后重试；持续失败可能是平台风控。'}

@app.post('/parse')
def parse_post(payload:dict=Body(default={}),x_api_key:str=Header(default='')):
    text=payload.get('text','')
    if isinstance(text,list): text='\n'.join(str(v) for v in text)
    if not isinstance(text,str): text=str(text)
    return parse(text,x_api_key)

@app.get('/file/{job}/{index}/{filename}')
def media(job:str,index:int,filename:str,expires:int,sig:str):
    if not re.fullmatch('[a-f0-9]{32}',job) or index<0 or time.time()>expires or not hmac.compare_digest(sig,signature(job,index,expires)):
        raise HTTPException(403,'下载链接已过期，请重新运行快捷指令')
    folder=CACHE/job
    try:
        manifest=json.loads((folder/'manifest.json').read_text())
        if expires!=manifest['expires']: raise ValueError()
        entry=manifest['entries'][index]
    except Exception:
        raise HTTPException(404,'下载任务不存在，请重新运行快捷指令')
    ext='mp4' if entry['kind']=='video' else 'jpg'
    target=folder/f'{index}.{ext}'
    with LOCK:
        if not target.exists():
            downloaded=False
            for source in entry['sources'][:4]:
                raw=folder/f'{index}.{secrets.token_hex(4)}.part'
                r=s=None
                try:
                    r,s=fetch(source,MEDIA_HOSTS,stream=True)
                    limit=(300 if ext=='mp4' else 30)*1024*1024
                    size=0
                    with raw.open('wb') as f:
                        for chunk in r.iter_content(chunk_size=256*1024):
                            size+=len(chunk)
                            if size>limit: raise ValueError('文件过大')
                            f.write(chunk)
                    if ext=='jpg':
                        with Image.open(raw) as im:
                            ImageOps.exif_transpose(im).convert('RGB').save(target,'JPEG',quality=97)
                        raw.unlink()
                    else:
                        with raw.open('rb') as f: header=f.read(32)
                        if b'ftyp' not in header: raise ValueError('不是 MP4 文件')
                        raw.replace(target)
                    downloaded=True; break
                except Exception:
                    raw.unlink(missing_ok=True)
                finally:
                    if r is not None: r.close()
                    if s is not None: s.close()
            if not downloaded: raise HTTPException(502,'媒体下载失败，请重新运行快捷指令')
    return FileResponse(target,media_type='video/mp4' if ext=='mp4' else 'image/jpeg',filename=f'{job[:8]}-{index+1:02}.{ext}',headers={'Cache-Control':'private, max-age=300'})

@app.get('/shortcut.shortcut')
def shortcut():
    p=ROOT/'media-saver.shortcut'
    if not p.exists(): raise HTTPException(503,'快捷指令正在生成')
    return FileResponse(p,media_type='application/octet-stream',filename='抖音小红书存相册.shortcut')

@app.get('/install/{code}',response_class=HTMLResponse)
def install(code:str):
    if not hmac.compare_digest(code,CONFIG['install']): raise HTTPException(404)
    page=(ROOT/'install.html').read_text()
    return page.replace('{{KEY}}',html.escape(KEY)).replace('{{BASE}}',html.escape(BASE))

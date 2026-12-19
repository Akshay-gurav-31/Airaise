"""Local server. Technical errors go to the log; users see short generic messages."""
import json,os,logging,re,urllib.request,urllib.error
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs
from pathlib import Path

# Load local provider keys without overriding variables set in the shell.
env_file = Path(__file__).resolve().with_name(".env")
if env_file.exists():
 for line in env_file.read_text(encoding="utf-8-sig").splitlines():
  name, sep, value = line.partition("=")
  if sep and name.strip() in ("OPENAQ_API_KEY","OPENWEATHERMAP_API_KEY"):
   os.environ.setdefault(name.strip(), value.strip().strip(chr(34)).strip(chr(39)))

from core.data import get_snapshot
from core.evaluation import metrics
from core.locations import search_locations,validate_locations,reverse_location_response
from core.weather_tiles import weather_tile, provider_status
logging.basicConfig(level=logging.INFO); log=logging.getLogger("caw")
CSP="default-src 'self' https: data:; script-src 'self' 'unsafe-inline' https://unpkg.com https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' https://unpkg.com https://cdn.jsdelivr.net; img-src 'self' data: https:; connect-src 'self' https:"
OW_TILE_RE=re.compile(r"^/api/ow-tile/(temp_new|wind_new|clouds_new|precipitation_new)/([0-9]{1,2})/([0-9]+)/([0-9]+)\.png$")
class H(BaseHTTPRequestHandler):
 def send(self,code,body,ctype):
  raw=body if isinstance(body,bytes) else body.encode()
  self.send_response(code)
  for k,v in (("Content-Type",ctype),("Content-Length",str(len(raw))),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff"),("Content-Security-Policy",CSP)): self.send_header(k,v)
  self.end_headers(); self.wfile.write(raw)
 def send_video(self,head_only=False):
  filename="sky-background.mp4" if urlparse(self.path).path.endswith("/sky-background.mp4") else "sky.mp4"
  path=Path(__file__).resolve().parent.joinpath("web",filename)
  if not path.is_file():
   self.send_response(404); self.send_header("Content-Length","0"); self.end_headers(); return
  size=path.stat().st_size
  start,end=0,size-1
  requested=self.headers.get("Range")
  if requested:
   match=re.fullmatch(r"bytes=(\d*)-(\d*)",requested.strip())
   if match and any(match.groups()) and size:
    first,last=match.groups()
    if first:
     start=int(first); end=min(int(last),size-1) if last else size-1
    else:
     start=max(0,size-int(last)); end=size-1
   else:
    start,end=size,-1
   if start>=size or start>end:
    self.send_response(416); self.send_header("Content-Range",f"bytes */{size}")
    self.send_header("Content-Length","0"); self.end_headers(); return
  self.send_response(206 if requested else 200)
  self.send_header("Content-Type","video/mp4")
  self.send_header("Content-Length",str(max(0,end-start+1)))
  self.send_header("Accept-Ranges","bytes")
  self.send_header("Cache-Control","no-cache")
  if requested: self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
  self.end_headers()
  if head_only: return
  with path.open("rb") as stream:
   stream.seek(start); remaining=end-start+1
   while remaining>0:
    chunk=stream.read(min(65536,remaining))
    if not chunk: break
    try: self.wfile.write(chunk)
    except (BrokenPipeError,ConnectionResetError): break
    remaining-=len(chunk)
 def do_HEAD(self):
  if urlparse(self.path).path in ("/sky.mp4","/web/sky.mp4","/sky-background.mp4"): return self.send_video(True)
  self.send_response(404); self.send_header("Content-Length","0"); self.end_headers()
 def do_GET(self):
  u=urlparse(self.path); q=parse_qs(u.query)
  if u.path in ("/sky.mp4","/web/sky.mp4","/sky-background.mp4"): return self.send_video()
  if u.path=="/api/advice":
   try:
    try: hours=int(q.get("hours",["2"])[0])
    except ValueError: return self.send(400,json.dumps({"error":"bad_request","message":"hours must be a number: choose 1, 2 or 3."}),"application/json")
    if hours not in (1,2,3): return self.send(400,json.dumps({"error":"invalid_duration","message":"Choose a practice duration of 1, 2 or 3 hours."}),"application/json")
    mode=q.get("mode",["live"])[0].lower()
    if mode!="live": return self.send(400,json.dumps({"error":"live_only","message":"Only live data is available."}),"application/json")
    try:
     custom=validate_locations(json.loads(q.get("locations",["[]"])[0]))
     focus=validate_locations([json.loads(q["focus"][0])])[0] if "focus" in q else None
     scope=q.get("scope",["all"])[0]
     if scope not in ("all","saved"): raise ValueError("Unknown comparison scope.")
    except (ValueError,TypeError) as e:
     return self.send(400,json.dumps({"error":"invalid_locations","message":str(e)}),"application/json")
    return self.send(200,json.dumps(get_snapshot(hours,mode,q.get("scenario",["elevated"])[0],custom,q.get("refresh",["0"])[0]=="1",focus,scope),default=str),"application/json")
   except Exception:
    log.exception("advice failed")
    return self.send(503,json.dumps({"error":"data_unavailable","message":"Air-quality data is temporarily unavailable. Please try again shortly."}),"application/json")
  if u.path=="/api/locations/reverse":
   status,result=reverse_location_response(q.get("lat",[None])[0],q.get("lon",[None])[0])
   return self.send(status,json.dumps(result),"application/json")
  if u.path=="/api/locations/search":
   try: return self.send(200,json.dumps({"results":search_locations(q.get("q",[""])[0])}),"application/json")
   except Exception:
    log.exception("location search failed")
    return self.send(503,json.dumps({"error":"Location search is unavailable. Enter coordinates instead."}),"application/json")
  if u.path=="/api/evaluation": return self.send(200,json.dumps(metrics()),"application/json")
  if u.path=="/api/health":
   return self.send(200,json.dumps(provider_status()),"application/json")
  if u.path.startswith("/api/ow-tile/"): return self.send(*weather_tile(u.path))
  if u.path in ("/","/index.html"): return self.send(200,Path(__file__).resolve().parent.joinpath("web","index.html").read_bytes(),"text/html; charset=utf-8")
  if u.path in ("/logo-mark.png","/favicon.ico","/apple-touch-icon.png","/icon-192.png","/icon-512.png"):
   asset=Path(__file__).resolve().parent.joinpath("web",u.path[1:])
   if asset.is_file(): return self.send(200,asset.read_bytes(),"image/x-icon" if u.path.endswith(".ico") else "image/png")
  if u.path in ("/config.js","/sky-poster.jpg"):
   asset=Path(__file__).resolve().parent.joinpath("web",u.path[1:])
   if asset.is_file(): return self.send(200,asset.read_bytes(),"text/javascript; charset=utf-8" if u.path.endswith(".js") else "image/jpeg")
  if u.path in ("/bg.png","/web/bg.png"):
   img=Path(__file__).resolve().parent.joinpath("web","bg.png")
   if img.is_file(): return self.send(200,img.read_bytes(),"image/png")
  return self.send(404,"Not found","text/plain")
 def log_message(self,*a): pass
if __name__=="__main__":
 print("Airaise - http://127.0.0.1:8000 (live providers only)")
 ThreadingHTTPServer(("127.0.0.1",8000),H).serve_forever()

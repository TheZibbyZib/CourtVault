import base64, json, os, sqlite3, subprocess, tempfile, hmac
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlsplit
from pathlib import Path
DB=os.environ.get('DB_PATH','/data/vault.db'); PASSWORD=os.environ.get('COURTVAULT_PASSWORD',''); VERSION='3.0.0'
Path(DB).parent.mkdir(parents=True,exist_ok=True)
def db():
    con=sqlite3.connect(DB,timeout=15); con.execute('CREATE TABLE IF NOT EXISTS vault (id INTEGER PRIMARY KEY, revision INTEGER NOT NULL, payload TEXT NOT NULL)'); con.execute("INSERT OR IGNORE INTO vault VALUES (1,0,'[]')"); con.commit(); return con
with db(): pass
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a,directory=str(Path(__file__).parent/'app'),**kw)
    def reply(self,status,obj):
        body=json.dumps(obj).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    def auth(self):
        if not PASSWORD:return True
        expected='Basic '+base64.b64encode(('vault:'+PASSWORD).encode()).decode()
        if hmac.compare_digest(self.headers.get('Authorization','').encode(),expected.encode()):return True
        self.send_response(401);self.send_header('WWW-Authenticate','Basic realm="CourtVault"');self.end_headers();return False
    def do_GET(self):
        if not self.auth():return
        path=urlsplit(self.path).path
        if path=='/api/vault':
            with db() as c:r,p=c.execute('SELECT revision,payload FROM vault WHERE id=1').fetchone()
            return self.reply(200,{'revision':r,'cards':json.loads(p)})
        if path=='/api/version':return self.reply(200,{'version':VERSION})
        if path.startswith('/api/'):return self.reply(404,{'error':'Not found'})
        super().do_GET()
    def do_HEAD(self):
        if self.auth():super().do_HEAD()
    def do_POST(self):
        if not self.auth():return
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(415,{'error':'JSON required'})
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=50_000_000:return self.reply(413,{'error':'Request too large'})
            obj=json.loads(self.rfile.read(size)); path=urlsplit(self.path).path
            if path=='/api/vault':
                cards=obj['cards'];rev=obj['revision']
                if not isinstance(cards,list) or not isinstance(rev,int) or any(not isinstance(c,dict) or not isinstance(c.get('id'),str) or not isinstance(c.get('player'),str) or not c['player'].strip() for c in cards) or len({c['id'] for c in cards})!=len(cards):raise ValueError()
                with db() as c:
                    n=c.execute('UPDATE vault SET revision=revision+1,payload=? WHERE id=1 AND revision=?',(json.dumps(cards),rev)).rowcount
                return self.reply(200,{'revision':rev+1}) if n else self.reply(409,{'error':'Collection changed on another device; reload before retrying'})
            if path=='/api/ocr':
                raw=base64.b64decode(obj['image'].split(',',1)[1],validate=True)
                if len(raw)>5_000_000:raise ValueError()
                with tempfile.NamedTemporaryFile(suffix='.jpg') as f:
                    f.write(raw);f.flush(); result=subprocess.run(['tesseract',f.name,'stdout','--psm','11'],capture_output=True,text=True,timeout=25)
                return self.reply(200,{'text':result.stdout.strip()}) if result.returncode==0 else self.reply(422,{'error':'OCR failed'})
            return self.reply(404,{'error':'Not found'})
        except (ValueError,KeyError,TypeError,AttributeError,IndexError):return self.reply(400,{'error':'Invalid request'})
        except subprocess.TimeoutExpired:return self.reply(504,{'error':'OCR timed out'})
    def end_headers(self):
        self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Cache-Control','no-cache');super().end_headers()
if __name__=='__main__':ThreadingHTTPServer(('0.0.0.0',80),Handler).serve_forever()

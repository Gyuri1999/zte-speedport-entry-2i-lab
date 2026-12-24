import http.server, os, time, sys
BLOB = os.urandom(1 << 20)
PAGE = b"""<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<title>Wi-Fi test</title><body style="font:20px sans-serif;padding:1em">
<h3>NetBSD-Speedport Wi-Fi test</h3><button id=b style="font-size:24px;padding:.5em 1em">Start</button><pre id=o></pre>
<script>
const o=document.getElementById('o');
async function run(){o.textContent='download...\\n';
 let t=performance.now(),n=0;const r=await fetch('/blob?mb=24&'+Math.random());const rd=r.body.getReader();
 for(;;){const {done,value}=await rd.read();if(done)break;n+=value.length;}
 const down=n*8/1e6/((performance.now()-t)/1000);o.textContent+='down '+down.toFixed(2)+' Mb/s\\nupload...\\n';
 const buf=new Uint8Array(8<<20);t=performance.now();await fetch('/up',{method:'POST',body:buf});
 const up=buf.length*8/1e6/((performance.now()-t)/1000);o.textContent+='up '+up.toFixed(2)+' Mb/s\\n';
 fetch('/result?down='+down.toFixed(2)+'&up='+up.toFixed(2));}
document.getElementById('b').onclick=run;
</script>"""
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path.startswith('/blob'):
            mb = 24
            self.send_response(200); self.send_header('Content-Type','application/octet-stream')
            self.send_header('Content-Length', str(mb << 20)); self.send_header('Cache-Control','no-store'); self.end_headers()
            for _ in range(mb): self.wfile.write(BLOB)
        elif self.path.startswith('/result'):
            print(time.strftime('%H:%M:%S'), 'RESULT', self.path.split('?')[1], flush=True)
            self.send_response(204); self.send_header('Content-Length','0'); self.end_headers()
        else:
            self.send_response(200); self.send_header('Content-Type','text/html'); self.send_header('Content-Length', str(len(PAGE))); self.end_headers(); self.wfile.write(PAGE)
    def do_POST(self):
        n = int(self.headers.get('Content-Length', 0))
        while n > 0: n -= len(self.rfile.read(min(n, 65536)))
        self.send_response(204); self.send_header('Content-Length','0'); self.end_headers()
http.server.ThreadingHTTPServer((sys.argv[1] if len(sys.argv) > 1 else '192.168.1.2', 8080), H).serve_forever()

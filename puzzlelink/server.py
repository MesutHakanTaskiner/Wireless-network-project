"""Local HTTP dashboard. Simulation and experiments use separate UDP sockets."""
import argparse
import csv
import io
import json
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from .engine import Config, Simulation
from .experiments import run_sweep
from .model import UtilityModel

ROOT = Path(__file__).resolve().parent.parent


class App:
    def __init__(self,remote=None):
        self.lock = threading.RLock()
        self.model = UtilityModel()
        self.remote=remote
        self.sim = self.create_sim(Config())
        self.running = False
        self.speed = 4
        self.stopping = False
        self.experiment = {'running':False,'finished':0,'total':0,'error':None}
        threading.Thread(target=self.loop,daemon=True).start()

    def create_sim(self,config):
        if self.remote:
            from .remote import RemoteSimulation
            host,port,key=self.remote
            return RemoteSimulation(config,host,port,key,self.model)
        return Simulation(config,self.model)

    def loop(self):
        while not self.stopping:
            time.sleep(1/self.speed)
            with self.lock:
                if self.running:
                    try:
                        self.sim.step()
                        if self.sim.done:
                            self.running = False
                    except Exception as exc:
                        self.running = False
                        self.sim.event('error',str(exc))

    def state(self):
        with self.lock:
            return {**self.sim.snapshot(),'running':self.running,'speed':self.speed,
                    'experiment':dict(self.experiment)}

    def command(self, data):
        action = data.get('action')
        with self.lock:
            if action=='reset':
                config = Config.parse(data.get('config',{}))
                self.running = False
                new_sim = self.create_sim(config)
                self.sim.close()
                self.sim = new_sim
            elif action=='play':
                if not self.sim.done:
                    self.running = True
            elif action=='pause':
                self.running = False
            elif action=='step':
                self.running = False
                self.sim.step()
            elif action=='speed':
                speed = data.get('speed')
                if type(speed) not in (int,float) or speed not in (1,2,4,8,12):
                    raise ValueError('Invalid speed')
                self.speed = speed
            elif action=='experiment':
                if self.experiment['running']:
                    raise ValueError('An experiment is already running')
                self.experiment = {'running':True,'finished':0,'total':1920,'error':None}
                threading.Thread(target=self.sweep,daemon=True).start()
            else:
                raise ValueError('Unknown action')
        return self.state()

    def sweep(self):
        def progress(done,total):
            with self.lock:
                self.experiment.update(finished=done,total=total)
        try:
            run_sweep(repeats=10,progress=progress)
        except Exception as exc:
            with self.lock:
                self.experiment['error'] = str(exc)
        finally:
            with self.lock:
                self.experiment['running'] = False


def serve(port=8765, open_browser=False,remote=None):
    app = App(remote)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def respond(self, data, mime='application/json; charset=utf-8', status=200, download=None):
            if not isinstance(data,bytes):
                data = json.dumps(data,ensure_ascii=False,allow_nan=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            if download:
                self.send_header('Content-Disposition',f'attachment; filename="{download}"')
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path=='/api/state':
                return self.respond(app.state())
            if path=='/api/results':
                result = ROOT/'results/experiments.json'
                return self.respond(json.loads(result.read_text(encoding='utf-8')) if result.exists() else {'summary':{},'runs':[]})
            if path=='/api/export':
                return self.respond(app.state(),download='puzzlelink-session.json')
            files = {'/':('web/index.html','text/html; charset=utf-8'),
                     '/app.js':('web/app.js','application/javascript; charset=utf-8'),
                     '/i18n.js':('web/i18n.js','application/javascript; charset=utf-8'),
                     '/style.css':('web/style.css','text/css; charset=utf-8'),
                     '/runs.csv':('results/runs.csv','text/csv; charset=utf-8'),
                     '/report.pdf':('output/pdf/PuzzleLink-R-Final-Report.pdf','application/pdf')}
            if path not in files:
                return self.respond({'error':'Not found'},status=404)
            name,mime = files[path]
            target = ROOT/name
            if not target.is_file():
                return self.respond({'error':'File not generated yet'},status=404)
            return self.respond(target.read_bytes(),mime,download=target.name if path.endswith(('.csv','.pdf')) else None)

        def do_POST(self):
            if self.path!='/api/control':
                return self.respond({'error':'Not found'},status=404)
            # Browser cross-origin writes to localhost are rejected.
            origin = self.headers.get('Origin')
            if origin and origin != f'http://127.0.0.1:{port}' and origin != f'http://localhost:{port}':
                return self.respond({'error':'Origin rejected'},status=403)
            try:
                size = int(self.headers.get('Content-Length','0'))
                if not 0<size<=8192:
                    raise ValueError('Invalid request length')
                data = json.loads(self.rfile.read(size))
                if not isinstance(data,dict):
                    raise ValueError('Object required')
                self.respond(app.command(data))
            except (ValueError,TypeError) as exc:
                self.respond({'error':str(exc)},status=400)
            except (TimeoutError,RuntimeError,OSError) as exc:
                self.respond({'error':str(exc)},status=503)

    server = ThreadingHTTPServer(('127.0.0.1',port),Handler)
    print(f'PuzzleLink-R ready: http://127.0.0.1:{port}',flush=True)
    if open_browser:
        webbrowser.open(f'http://127.0.0.1:{port}')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.stopping = True
        server.server_close()
        with app.lock:
            app.sim.close()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--port',type=int,default=8765)
    p.add_argument('--open',action='store_true')
    p.add_argument('--remote-host',help='Laptop 2 scheduler IPv4 address')
    p.add_argument('--remote-port',type=int,default=9900)
    p.add_argument('--key-file',type=Path)
    args = p.parse_args()
    remote=None
    if args.remote_host:
        if not args.key_file:p.error('--remote-host requires --key-file')
        remote=(args.remote_host,args.remote_port,args.key_file.read_text().strip())
    serve(args.port,args.open,remote)

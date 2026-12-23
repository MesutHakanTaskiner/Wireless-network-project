"""End-to-end local HTTP integration, isolated server process and UDP endpoints."""
import json
import argparse
import secrets
import socket
import subprocess
import sys
import time
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--remote',action='store_true');args=parser.parse_args()
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    temp=tempfile.TemporaryDirectory();scheduler=None
    command=[sys.executable,'-m','puzzlelink.server','--port',str(port)]
    if args.remote:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.bind(('127.0.0.1',0));remote_port=sock.getsockname()[1]
        keyfile=Path(temp.name)/'test.key';keyfile.write_text(secrets.token_hex(32),encoding='ascii')
        scheduler=subprocess.Popen([sys.executable,'-m','puzzlelink.remote','--quiet','--port',str(remote_port),'--key-file',str(keyfile)],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        # Both processes import the model. A brief readiness probe is done by the gateway RPC retries.
        time.sleep(.5)
        command+=['--remote-host','127.0.0.1','--remote-port',str(remote_port),'--key-file',str(keyfile)]
    process=subprocess.Popen(command,
        cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    base=f'http://127.0.0.1:{port}'
    def get(path):
        with urllib.request.urlopen(base+path,timeout=5) as response:
            return response.read()
    def post(data,origin=None):
        headers={'Content-Type':'application/json'}
        if origin: headers['Origin']=origin
        req=urllib.request.Request(base+'/api/control',json.dumps(data).encode(),headers)
        return json.load(urllib.request.urlopen(req,timeout=5))
    checks=[]
    try:
        for _ in range(100):
            try:
                initial=json.loads(get('/api/state'))
                break
            except (urllib.error.URLError,ConnectionError):
                if process.poll() is not None:
                    raise RuntimeError(process.communicate()[1].decode(errors='replace'))
                time.sleep(.1)
        else: raise TimeoutError('Local server readiness timeout')
        assert len(initial['robots'])==3 and initial['tick']==0
        if args.remote:assert initial['remote']['host']=='127.0.0.1'
        checks.append('initial independent robot states')
        for _ in range(12): state=post({'action':'step'})
        assert state['tick']==12
        assert state['metrics']['data_packets']>0 and state['metrics']['ack_packets']>0
        assert any(r['link_feedback']['since_ack']<12 for r in state['robots'])
        checks.append('12 steps, real UDP DATA/ACK and ACK feedback')
        assert json.loads(get('/api/export'))['tick']==12
        checks.append('session JSON export')
        for asset in ('/','/style.css','/app.js','/api/results'):
            assert len(get(asset))>0
        for asset,filename in (('/runs.csv','results/runs.csv'),('/report.pdf','output/pdf/PuzzleLink-R-Final-Report.pdf')):
            if (ROOT/filename).is_file():assert len(get(asset))>0
            else:
                try:get(asset)
                except urllib.error.HTTPError as exc:assert exc.code==404
                else:raise AssertionError('An absent generated artifact was served')
        checks.append('HTML/JS/CSS/results endpoints and optional generated artifacts')
        for data in ({'action':'reset','config':{'loss':-1}},{'action':'speed','speed':99}):
            try: post(data)
            except urllib.error.HTTPError as exc: assert exc.code==400
            else: raise AssertionError('Invalid input was accepted')
        checks.append('configuration validation')
        try: post({'action':'step'},'http://untrusted.example')
        except urllib.error.HTTPError as exc: assert exc.code==403
        else: raise AssertionError('Cross-origin write was accepted')
        checks.append('cross-origin mutation rejection')
        before=post({'action':'play'})['tick']
        time.sleep(.65)
        state=post({'action':'pause'})
        assert state['tick']>before and not state['running']
        checks.append('play/pause background simulation')
        reset=post({'action':'reset','config':{'method':'fifo','seed':1001,'layout':'scattered'}})
        assert reset['tick']==0 and reset['config']['method']=='fifo'
        assert reset['udp_ports']!=initial['udp_ports']
        checks.append('configuration reset and socket replacement')
        result={'status':'passed','checks':checks,'browser_visual_qa':'HTTP checks only'}
        result['mode']='two independent local processes' if args.remote else 'local'
        name='remote_http_verification.json' if args.remote else 'http_verification.json'
        (ROOT/'results').mkdir(exist_ok=True)
        (ROOT/'results'/name).write_text(json.dumps(result,indent=2),encoding='utf-8')
        print(json.dumps(result,indent=2))
    finally:
        process.terminate()
        try: process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill();process.communicate()
        if scheduler:
            scheduler.terminate()
            try:scheduler.communicate(timeout=5)
            except subprocess.TimeoutExpired:scheduler.kill();scheduler.communicate()
        temp.cleanup()


if __name__=='__main__': main()

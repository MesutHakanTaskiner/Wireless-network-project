"""Exercise the two-laptop CLI unchanged using two independent local processes."""
import json
import secrets
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as temporary:
        key=Path(temporary)/'local-test.key';key.write_text(secrets.token_hex(32),encoding='ascii')
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        server=subprocess.Popen([sys.executable,'-m','puzzlelink.remote','--quiet','--port',str(port),'--key-file',str(key)],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            ready=server.stdout.readline()
            if 'ready' not in ready:raise RuntimeError(server.stderr.read())
            command=[sys.executable,'scripts/run_remote_experiment.py','--host','127.0.0.1','--port',str(port),
                '--key-file',str(key),'--repeats','2','--tick-seconds','0','--network-label','two-process-loopback',
                '--output','results/remote-loopback']
            result=subprocess.run(command,cwd=ROOT,capture_output=True,text=True)
            print(result.stdout)
            if result.returncode:raise RuntimeError(result.stderr)
            data=json.loads((ROOT/'results/remote-loopback/summary.json').read_text())
            assert len(data['runs'])==8
            assert all(r['completion_rate']==1 for r in data['runs'])
            assert all(r['lan_gateway_tx_bytes']>0 and r['lan_gateway_rx_bytes']>0 for r in data['runs'])
            (ROOT/'results/remote_run_verification.json').write_text(json.dumps({'passed':True,'runs':8,
                'all_tasks_completed':True,'physical_two_computers_tested':False,
                'scope':'two independent processes, real UDP loopback, same CLI used on two laptops'},indent=2),encoding='utf-8')
        finally:
            server.terminate()
            try:server.communicate(timeout=5)
            except subprocess.TimeoutExpired:server.kill();server.communicate()


if __name__=='__main__':main()

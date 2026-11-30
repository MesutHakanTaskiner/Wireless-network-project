"""Run and persist Python plus frontend unit-test evidence."""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    commands=[[sys.executable,'-m','unittest','discover','-s','tests','-v'],['node','--test','tests/frontend.test.cjs']]
    evidence=[]
    for command in commands:
        start=time.perf_counter()
        result=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace')
        output=result.stdout+result.stderr
        evidence.append({'command':command,'exit_code':result.returncode,'seconds':time.perf_counter()-start,'output':output})
        print(output,flush=True)
    path=ROOT/'results/test_verification.json'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps({'passed':all(r['exit_code']==0 for r in evidence),'suites':evidence},indent=2),encoding='utf-8')
    return 0 if all(r['exit_code']==0 for r in evidence) else 1


if __name__=='__main__':sys.exit(main())

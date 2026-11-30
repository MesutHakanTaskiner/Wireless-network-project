"""Generate a local pre-shared experiment key without displaying it."""
import argparse
import secrets
from pathlib import Path

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,default=Path('session.key'))
    args=parser.parse_args()
    # Exclusive creation prevents silently changing a key already shared with Laptop 2.
    with args.output.open('x',encoding='ascii') as f:f.write(secrets.token_hex(32)+'\n')
    print('Shared experiment key created. Copy the same file to the other laptop.')

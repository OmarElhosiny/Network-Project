import argparse
import struct
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from protocol import decode,NAMES,FRAGMENT

p = argparse.ArgumentParser()
p.add_argument('file')
p.add_argument('--task',type=int)
p.add_argument('--limit',type=int,default=25)
a = p.parse_args()
with open(a.file,'rb') as f:
    header = f.read(24)
    if len(header)!=24 or struct.unpack('<IHHIIII',header)[-1]!=147:
        raise SystemExit('Expected RJDAP socket-level USER0 PCAP')
    shown=0
    print('epoch_timestamp type worker task attempt flags fragment packet_bytes')
    while shown<a.limit:
        record=f.read(16)
        if not record:
            break
        sec,usec,size,_=struct.unpack('<IIII',record)
        data=f.read(size)
        mt,wid,task,attempt,payload,flags=decode(data)
        if a.task is not None and task!=a.task:
            continue
        fragment=(f'{FRAGMENT.unpack(payload[:4])[0]+1}/{FRAGMENT.unpack(payload[:4])[1]}' if flags else '-')
        print(f'{sec+usec/1e6:.6f} {NAMES[mt]} {wid} {task} {attempt} {flags} {fragment} {size}')
        shown+=1

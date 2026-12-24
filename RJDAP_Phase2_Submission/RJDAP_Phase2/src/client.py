import argparse
import logging
import socket
import time
from pathlib import Path
from protocol import *
from transport import Transport

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--host',default='127.0.0.1')
    ap.add_argument('--port',type=int,default=9999)
    ap.add_argument('--label',type=int,required=True)
    ap.add_argument('--output',default='results/manual')
    ap.add_argument('--compute-ms',type=float,default=2)
    ap.add_argument('--result-rto',type=float,default=.45)
    ap.add_argument('--loss',type=float,default=0)
    ap.add_argument('--seed',type=int,default=1)
    a = ap.parse_args()
    if a.result_rto <= 0 or a.compute_ms < 0 or not 0 <= a.loss < 1:
        ap.error('Invalid ranges')
    out = Path(a.output)
    out.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(filename=out/f'client_w{a.label}.log',filemode='w',level=logging.INFO,format='%(created).6f %(message)s')
    sock = socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    sock.settimeout(.005)
    addr = (socket.gethostbyname(a.host),a.port)
    wire = Transport(sock,a.loss,0,a.seed)
    cache, pending = {}, {}
    fragments = Reassembler()
    wid = 0
    last_join = last_heartbeat = 0
    started = time.monotonic()
    stopping = None
    def send(mt,task=0,attempt=0,payload=b''):
        wire.send(addr,mt,wid,task,attempt,payload)
    try:
        while True:
            now = time.monotonic()
            if now-started > 125:
                raise TimeoutError('Worker session exceeded 125 seconds')
            if stopping is not None and now-stopping > .85:
                logging.info('EXIT drops=%d',wire.dropped)
                break
            if not wid and now-last_join >= .2:
                send(JOIN)
                last_join = now
            if wid and stopping is None:
                if now-last_heartbeat >= .15:
                    send(HEARTBEAT)
                    last_heartbeat = now
                for task,(attempt,result,sent) in list(pending.items()):
                    if now-sent >= a.result_rto:
                        send(RESULT,task,attempt,result)
                        pending[task] = (attempt,result,now)
                        logging.info('RESULT_RETRANSMIT task=%d',task)
            try:
                data,source = wire.receive()
                if source != addr:
                    continue
                try:
                    msg = decode(data)
                    mt,w,task,attempt,payload,flags = msg
                    if mt == JOIN_ACK and not flags and not payload and w:
                        if not wid:
                            wid = w
                            logging.info('JOINED worker=%d',wid)
                        continue
                    if not wid or w != wid:
                        continue
                    msg = fragments.accept(msg)
                    if msg is None:
                        continue
                    mt,w,task,attempt,payload,flags = msg
                    if mt == STOP and not payload:
                        if stopping is None:
                            stopping = time.monotonic()
                            pending.clear()
                            logging.info('STOP_RECEIVED')
                        send(STOP_ACK)
                    elif mt == DISPATCH and stopping is None:
                        if task not in cache:
                            began = time.monotonic()
                            logging.info('COMPUTE_START task=%d',task)
                            if a.compute_ms:
                                time.sleep(a.compute_ms/1000)
                            cache[task] = calculate(payload)
                            logging.info('COMPUTED task=%d compute_ms=%.6f',task,(time.monotonic()-began)*1000)
                        else:
                            logging.info('CACHE_HIT task=%d',task)
                        send(RESULT,task,attempt,cache[task])
                        pending[task] = (attempt,cache[task],time.monotonic())
                    elif mt == ACK and not payload:
                        if task in pending and pending[task][0] == attempt:
                            del pending[task]
                        logging.info('ACKED task=%d attempt=%d',task,attempt)
                except ValueError as e:
                    logging.info('BAD_PACKET error=%s',e)
            except socket.timeout:
                pass
    finally:
        sock.close()

if __name__ == '__main__':
    main()

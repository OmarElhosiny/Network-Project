import csv
import heapq
import logging
import random
import struct
import time
from protocol import decode, NAMES, packets

class SocketTrace:
    def __init__(self, directory):
        self.raw = open(directory/'socket_trace_user0.pcap', 'wb')
        self.raw.write(struct.pack('<IHHIIII', 0xa1b2c3d4, 2, 4, 0, 0, 512, 147))
        self.events = open(directory/'packet_events.csv', 'w', newline='')
        self.writer = csv.writer(self.events)
        self.writer.writerow(['timestamp_epoch','direction','peer_ip','peer_port','type','worker','task','attempt','flags','bytes'])

    def record(self, direction, data, addr):
        now = time.time()
        sec = int(now)
        self.raw.write(struct.pack('<IIII',sec,int((now-sec)*1000000),len(data),len(data)) + data)
        try:
            mt,wid,task,attempt,payload,flags = decode(data)
            info = [NAMES[mt],wid,task,attempt,flags]
        except ValueError:
            info = ['INVALID','','','','']
        self.writer.writerow([f'{now:.6f}',direction,*addr,*info,len(data)])

    def close(self):
        self.raw.close()
        self.events.close()

class Transport:
    def __init__(self, sock, loss=0, delay_ms=0, seed=1, trace=None):
        self.sock = sock
        self.loss = loss
        self.delay = delay_ms/1000
        self.rng = random.Random(seed)
        self.queue = []
        self.seq = 0
        self.trace = trace
        self.tx = self.rx = self.dropped = 0

    def describe(self, direction, data, addr):
        try:
            mt,wid,task,attempt,payload,flags = decode(data)
            logging.info('%s %s worker=%d task=%d attempt=%d flags=%d bytes=%d peer=%s:%d',
                         direction,NAMES[mt],wid,task,attempt,flags,len(data),*addr)
        except ValueError as e:
            logging.info('%s BAD_PACKET bytes=%d peer=%s:%d error=%s',direction,len(data),*addr,e)

    def send(self, addr, mt, wid=0, task=0, attempt=0, payload=b''):
        for data in packets(mt,wid,task,attempt,payload):
            if self.loss and self.rng.random() < self.loss:
                self.dropped += 1
                self.describe('DROP_SIM',data,addr)
            elif self.delay:
                self.seq += 1
                heapq.heappush(self.queue,(time.monotonic()+self.delay,self.seq,data,addr))
            else:
                self.transmit(data,addr)

    def transmit(self, data, addr):
        self.sock.sendto(data,addr)
        self.tx += 1
        self.describe('TX',data,addr)
        if self.trace:
            self.trace.record('TX',data,addr)

    def flush(self):
        now = time.monotonic()
        while self.queue and self.queue[0][0] <= now:
            _,_,data,addr = heapq.heappop(self.queue)
            self.transmit(data,addr)

    def receive(self):
        self.flush()
        data,addr = self.sock.recvfrom(65535)
        self.rx += 1
        self.describe('RX',data,addr)
        if self.trace:
            self.trace.record('RX',data,addr)
        return data,addr

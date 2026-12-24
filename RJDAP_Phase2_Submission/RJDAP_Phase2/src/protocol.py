import struct
import zlib
import time

VERSION = 1
JOIN, JOIN_ACK, HEARTBEAT, DISPATCH, RESULT, ACK, STOP, STOP_ACK = range(1, 9)
NAMES = dict(zip(range(1, 9), ['WORKER_JOIN', 'JOIN_ACK', 'HEARTBEAT', 'TASK_DISPATCH',
                               'TASK_RESULT', 'ACK_RESULT', 'SESSION_STOP', 'STOP_ACK']))
HEADER = struct.Struct('!BBBBIHHI')
FRAGMENT = struct.Struct('!HH')
MAX_PAYLOAD = 512 - HEADER.size
PART_SIZE = MAX_PAYLOAD - FRAGMENT.size
FRAGMENTED = 1
ANSWER = struct.Struct('!I')
TASK_SIZE = 160

def encode(msg_type, worker=0, task=0, attempt=0, payload=b'', flags=0):
    if len(payload) > MAX_PAYLOAD:
        raise ValueError('Packet exceeds 512 bytes')
    return HEADER.pack(VERSION, msg_type, flags, worker, task, attempt,
                       len(payload), zlib.crc32(payload)) + payload

def decode(data):
    if len(data) < HEADER.size:
        raise ValueError('Truncated header')
    ver, mt, flags, worker, task, attempt, size, crc = HEADER.unpack(data[:HEADER.size])
    payload = data[HEADER.size:]
    if ver != VERSION or mt not in NAMES or flags not in (0, FRAGMENTED):
        raise ValueError('Invalid header')
    if size != len(payload) or len(data) > 512 or zlib.crc32(payload) != crc:
        raise ValueError('Invalid length or CRC32')
    return mt, worker, task, attempt, payload, flags

def packets(mt, worker=0, task=0, attempt=0, payload=b''):
    if len(payload) <= MAX_PAYLOAD:
        return [encode(mt, worker, task, attempt, payload)]
    count = (len(payload) + PART_SIZE - 1) // PART_SIZE
    if count > 64:
        raise ValueError('Too many fragments')
    return [encode(mt, worker, task, attempt,
                   FRAGMENT.pack(i, count) + payload[i*PART_SIZE:(i+1)*PART_SIZE],
                   FRAGMENTED) for i in range(count)]

class Reassembler:
    def __init__(self):
        self.pending = {}

    def accept(self, message):
        mt, wid, task, attempt, payload, flags = message
        if not flags:
            return message
        if mt not in (DISPATCH, RESULT) or len(payload) <= FRAGMENT.size:
            raise ValueError('Invalid fragment')
        index, count = FRAGMENT.unpack(payload[:FRAGMENT.size])
        part = payload[FRAGMENT.size:]
        if not 2 <= count <= 64 or index >= count:
            raise ValueError('Invalid fragment index/count')
        if index < count - 1 and len(part) != PART_SIZE:
            raise ValueError('Invalid non-final fragment length')
        key = mt, wid, task, attempt
        now = time.monotonic()
        for k, value in list(self.pending.items()):
            if now - value[2] > 5:
                del self.pending[k]
        if key not in self.pending:
            self.pending[key] = (count, {}, now)
        old_count, parts, _ = self.pending[key]
        if old_count != count or (index in parts and parts[index] != part):
            del self.pending[key]
            raise ValueError('Conflicting fragment')
        parts[index] = part
        if len(parts) != count:
            return None
        del self.pending[key]
        return mt, wid, task, attempt, b''.join(parts[i] for i in range(count)), 0

def task_payload(task):
    return struct.pack('!' + 'I'*TASK_SIZE, *range(task*TASK_SIZE, (task+1)*TASK_SIZE))

def calculate(payload):
    if len(payload) != TASK_SIZE*4:
        raise ValueError('Invalid task payload')
    return ANSWER.pack(sum(i*i for i in struct.unpack('!'+'I'*TASK_SIZE, payload)) & 0xffffffff)

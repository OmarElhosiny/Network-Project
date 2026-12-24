import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from protocol import *

class ProtocolTests(unittest.TestCase):
    def test_header_roundtrip(self):
        data=encode(RESULT,2,8,1,ANSWER.pack(123))
        self.assertEqual(len(data),20)
        self.assertEqual(decode(data),(RESULT,2,8,1,ANSWER.pack(123),0))

    def test_crc_rejects_corruption(self):
        data=bytearray(encode(RESULT,2,8,1,ANSWER.pack(123)))
        data[-1]^=1
        with self.assertRaises(ValueError):
            decode(bytes(data))

    def test_mtu_rejects_oversize(self):
        with self.assertRaises(ValueError):
            encode(DISPATCH,payload=b'x'*497)

    def test_out_of_order_duplicate_fragments(self):
        original=task_payload(10)
        data=packets(DISPATCH,1,10,1,original)
        self.assertEqual(len(data),2)
        self.assertTrue(all(len(x)<=512 for x in data))
        receiver=Reassembler()
        self.assertIsNone(receiver.accept(decode(data[1])))
        self.assertIsNone(receiver.accept(decode(data[1])))
        message=receiver.accept(decode(data[0]))
        self.assertEqual(message[4],original)
        self.assertEqual(calculate(message[4]),ANSWER.pack(sum(x*x for x in range(1600,1760)) & 0xffffffff))

    def test_attempts_are_separate(self):
        receiver=Reassembler()
        p1=packets(DISPATCH,1,9,1,task_payload(9))
        p2=packets(DISPATCH,1,9,2,task_payload(9))
        self.assertIsNone(receiver.accept(decode(p1[0])))
        self.assertIsNone(receiver.accept(decode(p2[1])))
        self.assertEqual(receiver.accept(decode(p2[0]))[4],task_payload(9))

    def test_invalid_fragment_count(self):
        receiver=Reassembler()
        data=encode(DISPATCH,1,9,1,FRAGMENT.pack(0,1)+b'a',FRAGMENTED)
        with self.assertRaises(ValueError):
            receiver.accept(decode(data))

if __name__=='__main__':
    unittest.main()

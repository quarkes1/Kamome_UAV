from types import SimpleNamespace
import unittest
from taskmgr.bench_trace import BenchTrace


class TraceTests(unittest.TestCase):
    def test_drop(self):
        trace = BenchTrace()
        msg = SimpleNamespace(port=0, time_usec=123, servo5_raw=1150, servo6_raw=1150,
                              servo7_raw=1150, servo8_raw=1150)
        sample = lambda t: trace.sample(t, 'SERVO_OUTPUT_RAW', msg)
        self.assertIn('1150', sample(1))
        self.assertIsNone(sample(1.01))
        msg.servo5_raw = 1000
        self.assertIn('1000', sample(1.02))
        msg.servo5_raw = 1150
        self.assertIn('1150', sample(1.03))
        self.assertIn('rx_gap', sample(1.5))
        msg.port = 1
        self.assertIsNone(sample(2))

    def test_switch(self):
        trace = BenchTrace()
        msg = SimpleNamespace(time_boot_ms=1, **{f'chan{i}_raw': 999 for i in range(3,10)})
        msg.chan5_raw = 2000
        self.assertIn('2000', trace.sample(1, 'RC_CHANNELS', msg))
        msg.chan8_raw = 2000
        self.assertIn('2000, 999)', trace.sample(1.1, 'RC_CHANNELS', msg))

    def test_cancel_before_ack(self):
        from taskmgr.bench_trace import cancelled_before_ack
        self.assertTrue(cancelled_before_ack(973.410, None, True, True, 999))
        for args in [(None,None,True,True,999),(1,object(),True,True,999),
                     (1,None,False,True,999),(1,None,True,False,999),
                     (1,None,True,True,1500),(1,None,True,True,2000)]:
            self.assertFalse(cancelled_before_ack(*args))

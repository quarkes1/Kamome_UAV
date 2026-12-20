import unittest
from taskmgr.recover import Recovery


class RecoveryTests(unittest.TestCase):
    def test_two_cycles_wait_for_confirmed_disarm(self):
        gate = Recovery()
        for t, high, armed in [(1, True, False), (2, False, False), (3, True, True),
                               (4, False, True), (5, True, True)]:
            gate.rc(t, True, high, not high, armed)
            self.assertFalse(gate.done(False, t+.1))
        gate.rc(6, True, False, True, True)
        self.assertEqual(gate.cycles, 2)
        self.assertFalse(gate.done(True, 7))
        self.assertFalse(gate.done(False, 5))
        self.assertTrue(gate.done(False, 7))

    def test_interlock_change_drops_the_first_cycle(self):
        gate = Recovery()
        gate.rc(1, True, False, True, False)
        gate.rc(2, True, True, False, True)
        gate.rc(3, False, False, True, False)
        gate.rc(4, True, False, True, False)
        gate.rc(5, True, True, False, True)
        gate.rc(6, True, False, True, False)
        self.assertFalse(gate.done(False, 7))

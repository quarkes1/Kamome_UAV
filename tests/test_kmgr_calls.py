import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'taskmgr'))
from kmgr import Plan, parse

SOURCE = (ROOT / 'missions/hover.kmgr').read_text()
LEGACY = 'lidar\ntakeoff 0.8m\nhold 3s\nland\nlock\n'


class MissionTests(unittest.TestCase):
    def test_only_function_calls(self):
        self.assertEqual(parse(SOURCE), Plan(.8, 3))
        for source in (LEGACY, '# old comment\n' + SOURCE, SOURCE.replace('hold(3s);', 'hold 3s')):
            with self.subTest(source=source), self.assertRaises(ValueError):
                parse(source)

    def test_wrong_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'hover.kmsg'
            path.write_text(SOURCE)
            for command in (['./kamome', 'check'], ['./ptaskmgr', '--model']):
                result = subprocess.run(command + [str(path)], cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn('需要 .kmgr 文件', result.stderr)

    def test_comments_and_units(self):
        script = '''/* first
        line */ lidar_init ( ); takeoff( /* target */ 0.40m );
        hold(1.25s); // land();
        land(); wait_for_lock();'''
        self.assertEqual(parse(script), Plan(.4, 1.25))
        self.assertEqual(parse(script.replace('0.40m', '1.5m').replace('1.25s', '60s')), Plan(1.5, 60))

    def test_invalid_calls(self):
        for old, new in [
            ('lidar_init();', 'lidar'), ('lidar_init();', 'lidar_init(1);'),
            ('0.8m', '0.39m'), ('0.8m', '1.51m'), ('0.8m', '0.800m'),
            ('0.8m', '0.8'), ('0.8m', '0.8s'), ('0.8m', '0/**/.8m'),
            ('3s', '0s'), ('3s', '60.01s'), ('3s', '1s,2s'), ('3s', ''),
            ('hold(3s);', 'hold(3s)'), ('land();', 'arm();'), ('land();', ''),
            ('land();', 'land();land();'), ('wait_for_lock();', 'lock();'),
            ('land();\nwait_for_lock();', 'wait_for_lock();land();'),
            ('wait_for_lock();', 'wait_for_lock(); /*'), ('3s', '__import__("os")')
        ]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                parse(SOURCE.replace(old, new))
        for tail in ('\0', '// ' + '字'*1400, 'arm();'):
            with self.assertRaises(ValueError):
                parse(SOURCE + tail)

    def test_cli(self):
        for command in (['./kamome', 'check'], ['./ptaskmgr', '--model']):
            result = subprocess.run(command + ['missions/hover.kmgr'], cwd=ROOT,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_publish_and_boot(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, XDG_RUNTIME_DIR=tmp):
            import service
            path = Path(tmp) / 'current.kmgr'
            with patch.object(service, 'STORE', Path(tmp)), patch.object(service, 'MISSION', path), \
                    patch.object(service.Manager, 'start') as start:
                path.write_text(LEGACY)
                service.Manager().boot()
                start.assert_not_called()
                raw = SOURCE.encode()
                receipt = service.Manager().publish(raw)
                self.assertEqual(receipt['sha256'], hashlib.sha256(raw).hexdigest())
                self.assertTrue(receipt['started'])
                with self.assertRaises(ValueError):
                    service.save_plan(LEGACY.encode())
                self.assertEqual(path.read_bytes(), raw)
                start.reset_mock()
                service.Manager().boot()
                start.assert_called_once()

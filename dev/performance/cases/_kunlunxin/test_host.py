"""Test physical card allocation and foreign process detection."""
import unittest

from host import select


def inventory(*available):
    return [dict(physical_id=i, used_memory_mib=0 if i in available else 1,
                 utilization_percent=0) for i in range(8)]


class Selection(unittest.TestCase):
    def test_adjacency(self):
        self.assertEqual(select(inventory(0, 1, 3, 7), 2), [0, 1])
        with self.assertRaises(RuntimeError):
            select(inventory(3, 4, 7), 2)

    def test_zero_memory_and_activity_required(self):
        rows = inventory(5, 6, 7)
        rows[-1]['utilization_percent'] = 1
        self.assertEqual(select(rows, 2), [5, 6])
        with self.assertRaises(RuntimeError):
            select(rows, 1, [7])

    def test_explicit_inference_pair(self):
        rows = inventory(3, 4, 6)
        self.assertEqual(select(rows, 2, [4, 6]), [4, 6])
        for pair in ([3, 4], [4, 5], [6, 6], [6, 4], [6]):
            with self.assertRaises(RuntimeError):
                select(rows, 2, pair)

    def test_preselected_card_cannot_change_silently(self):
        self.assertEqual(select(inventory(1, 3), 1, [1]), [1])
        with self.assertRaises(RuntimeError):
            select(inventory(3), 1, [1])

    def test_toolkit_accepts_explicit_single_host_pair(self):
        self.assertEqual(select(inventory(1, 7), 2, [1, 7], toolkit=True), [1, 7])
        with self.assertRaises(RuntimeError):
            select(inventory(1, 7), 2, [1, 7])
        with self.assertRaises(RuntimeError):
            select(inventory(1, 7), 2, [1, 6], toolkit=True)


class Guard(unittest.TestCase):
    def test_stop_escapes_selector(self):
        from host import interrupt
        import selectors
        from unittest.mock import patch
        with selectors.PollSelector() as selector:
            with patch.object(selector, '_selector') as poll:
                poll.poll.side_effect = lambda timeout: interrupt(15, None)
                with self.assertRaisesRegex(RuntimeError, 'signal 15'):
                    selector.select(timeout=1)

    def test_device_process_sections(self):
        from guard import device_pids
        self.assertEqual(device_pids('    Processes             : None\n'), set())
        self.assertEqual(device_pids('    Processes\n        Process ID   : 211\n        Process ID : 238\n'),
                         {211, 238})
        with self.assertRaises(ValueError):
            device_pids('    Processes\n    truncated')

    def test_owned_processes_remain_usable(self):
        from unittest.mock import patch
        from guard import foreign_pids
        with patch('guard.subprocess.check_output', return_value='PID\n 21\n 22\n'), \
                patch('guard.os.path.exists', return_value=True):
            self.assertEqual(foreign_pids('self', {21, 22, 41}), {41})

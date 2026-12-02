"""Turning Signal off turns all of it off. Run: python -m unittest discover tests

No container is touched: podman/docker calls and HTTP probes are mocked.
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import notify

try:
    import desktop
except Exception:       # no PySide6 or no display libraries
    desktop = None


class SettingTests(unittest.TestCase):
    def test_signal_is_on_unless_turned_off(self):
        self.assertTrue(notify.signal_enabled({}))
        self.assertFalse(notify.signal_enabled({"signal_fallback": False}))

    def test_bot_does_not_start_when_signal_is_off(self):
        import signal_bot
        with mock.patch.object(signal_bot, "load_config", return_value={"signal_fallback": False, "sender_number": "+1"}), \
                mock.patch.object(signal_bot, "load_app_config", return_value={}), \
                mock.patch.object(signal_bot, "Memory"), mock.patch.object(signal_bot, "get_client"), \
                mock.patch.object(signal_bot, "wait_for_signal_api") as wait, \
                mock.patch.object(signal_bot, "receive_messages") as receive:
            signal_bot.run_bot()            # returns instead of polling forever
        wait.assert_not_called()
        receive.assert_not_called()


@unittest.skipIf(desktop is None, "the tray app can't be imported here")
class HealthCheckTests(unittest.TestCase):
    def check(self, signal_on, checker=None):
        checker = checker or desktop.HealthChecker()
        results = []
        checker.result.connect(results.append)
        cfg = {"signal_fallback": signal_on, "sender_number": "+1"}
        ok = mock.Mock(status_code=200, raise_for_status=mock.Mock(), json=mock.Mock(return_value=["+1"]))
        with mock.patch("notifier.load_config", return_value=cfg), \
                mock.patch("http_client.get", return_value=ok) as get, \
                mock.patch.object(desktop, "stop_signal_container", return_value=True) as stop, \
                mock.patch.object(desktop, "start_signal_container") as start:
            checker._check()
        return checker, results[-1], get, stop, start

    def test_off_stops_the_container_once_and_never_probes_signal(self):
        checker, out, get, stop, start = self.check(False)
        self.assertFalse(out["signal_on"])
        stop.assert_called_once()
        start.assert_not_called()
        self.assertEqual([c.args[0] for c in get.call_args_list], ["http://localhost:11434/api/tags"])
        _, _, _, stop_again, _ = self.check(False, checker)
        stop_again.assert_not_called()      # already stopped

    def test_on_probes_signal_and_leaves_the_container_running(self):
        _, out, get, stop, _ = self.check(True)
        self.assertTrue(out["signal_on"] and out["signal_api"] and out["signal_account"])
        stop.assert_not_called()


@unittest.skipIf(desktop is None, "the tray app can't be imported here")
class TrayTests(unittest.TestCase):
    def tray(self, signal_on, paused=False):
        bot = mock.Mock(running=signal_on)
        sched = mock.Mock(running=True)
        t = SimpleNamespace(signal_on=signal_on, paused=paused, services=[bot, sched, mock.Mock()],
                            health={}, signin_links={})
        return t, bot

    def test_switching_off_stops_the_bot_and_on_starts_it(self):
        t, bot = self.tray(signal_on=True)
        desktop.TrayApp.apply_signal_setting(t, False)
        bot.stop.assert_called_once()
        self.assertFalse(t.signal_on)
        desktop.TrayApp.apply_signal_setting(t, False)      # no change, nothing happens
        bot.stop.assert_called_once()
        desktop.TrayApp.apply_signal_setting(t, True)
        bot.start.assert_called_once()

    def test_not_started_while_paused(self):
        t, bot = self.tray(signal_on=False, paused=True)
        desktop.TrayApp.apply_signal_setting(t, True)
        bot.start.assert_not_called()

    def test_start_services_skips_the_bot_when_off(self):
        t, bot = self.tray(signal_on=False)
        t.refresh = mock.Mock()
        desktop.TrayApp.start_services(t)
        bot.start.assert_not_called()
        t.services[1].start.assert_called_once()
        t.services[2].start.assert_called_once()

    def test_status_ignores_signal_when_off(self):
        t, _ = self.tray(signal_on=False)
        t.health = {"signal_on": False, "ollama": True}      # no container, no bot: fine
        self.assertEqual(desktop.TrayApp.overall(t)[0], "ok")
        t.signal_on, t.health = True, {"signal_on": True, "ollama": True, "signal_configured": True,
                                        "signal_api": False}
        t.services[0].running = True
        self.assertEqual(desktop.TrayApp.overall(t), ("down", "Signal container is down"))


if __name__ == "__main__":
    unittest.main()

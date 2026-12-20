"""Run AppWatch's recording sequence with a real Mac demo window."""
import csv
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tempfile
import time
import tkinter as tk
from unittest.mock import patch
import psutil
from appwatch.ui import AppWatch
from appwatch.history import EventHistory


def main():
    with tempfile.TemporaryDirectory(prefix='appwatch-gui-') as folder:
        root = tk.Tk()
        errors = []
        root.report_callback_exception = lambda *error: errors.append(error)
        app = AppWatch(root, folder)
        def wait(predicate, timeout=15):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                root.update()
                snapshot = app.supervisor.snapshot()
                if errors:
                    raise AssertionError(errors)
                if predicate(snapshot):
                    return snapshot
                time.sleep(.03)
            raise AssertionError(app.supervisor.snapshot())
        try:
            root.geometry('980x740')
            root.update()
            assert app.cpu_canvas.winfo_height() >= 120, app.cpu_canvas.winfo_height()
            assert app.memory_canvas.winfo_height() >= 120
            # Policy, launch and action callbacks are the same as the visible buttons.
            app.recovery.set(True)
            app.limit.set('2')
            app.delay.set('0.2')
            app.apply_policy()
            app.launch_button.invoke()
            first = wait(lambda s: s['state'] == 'Running' and s['counter'] >= 2)
            assert app.values['pid'].cget('text') == str(first['pid'])
            app.buttons['load'].invoke()
            wait(lambda s: s['load'] and s['cpu'] > 1)
            app.buttons['suspend'].invoke()
            wait(lambda s: s['state'] == 'Suspended')
            time.sleep(.3)
            frozen = app.supervisor.snapshot()['counter']
            time.sleep(.5)
            root.update()
            assert app.supervisor.snapshot()['counter'] == frozen
            app.buttons['resume'].invoke()
            wait(lambda s: s['state'] == 'Running' and s['counter'] > frozen)
            app.buttons['crash'].invoke()
            second = wait(lambda s: s['state'] == 'Running' and s['pid'] != first['pid'] and s['counter'] > 0)
            assert second['restarts'] == 1
            assert not psutil.pid_exists(first['pid'])
            app.buttons['crash'].invoke()
            third = wait(lambda s: s['state'] == 'Running' and s['restarts'] == 2 and s['counter'] > 0)
            app.buttons['crash'].invoke()
            wait(lambda s: s['state'] == 'Limit reached' and str(app.launch_button.cget('state')) == 'normal')
            assert not psutil.pid_exists(third['pid'])
            assert any(app.cpu_canvas.type(item) == 'line' for item in app.cpu_canvas.find_all())
            output = Path(folder) / 'events.csv'
            with patch('appwatch.ui.filedialog.asksaveasfilename', return_value=str(output)):
                app.export()
            with output.open() as stream:
                rows = list(csv.DictReader(stream))
            assert any(row['event'] == 'Restart limit reached' for row in rows)
            assert len(EventHistory(Path(folder) / 'events.jsonl').rows()) == len(rows)
            # The automatic two-second crash mode uses the same visible demo.
            app.crash_loop.set(True)
            app.limit.set('1')
            app.apply_policy()
            app.launch_button.invoke()
            wait(lambda s: s['state'] == 'Running')
            wait(lambda s: s['state'] == 'Limit reached' and str(app.launch_button.cget('state')) == 'normal')
            # Disabling remains reliable with an unfinished/invalid policy edit.
            app.crash_loop.set(False)
            app.recovery.set(True)
            app.delay.set('1')
            app.limit.set('2')
            app.apply_policy()
            app.launch_button.invoke()
            wait(lambda s: s['state'] == 'Running' and s['counter'] >= 1)
            app.buttons['crash'].invoke()
            wait(lambda s: s['state'] == 'Restart pending')
            app.limit.set('')
            app.recovery.set(False)
            app.toggle_recovery()
            wait(lambda s: s['state'] == 'Stopped' and not s['policy']['enabled'] and str(app.launch_button.cget('state')) == 'normal')
            app.limit.set('2')
            # Finish with suspended-child cleanup.
            app.crash_loop.set(False)
            app.launch_button.invoke()
            last = wait(lambda s: s['state'] == 'Running' and s['counter'] >= 1)
            app.buttons['suspend'].invoke()
            wait(lambda s: s['state'] == 'Suspended')
            root.update()
            app.close()
            assert not psutil.pid_exists(last['pid'])
            assert not app.supervisor.alive
            print('VERIFIED: real demo window, charts, load, suspend/resume, crash/new PID, restart limit, crash loop, history/export and shutdown.', flush=True)
        finally:
            if not app.closed:
                app.close()


if __name__ == '__main__':
    main()

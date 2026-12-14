"""Desktop regression for repeated experiments, concurrency and cancellation."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import csv
import tempfile
import time
import tkinter as tk
from unittest.mock import patch
from PIL import Image
from workbench.ui import App


def main():
    with tempfile.TemporaryDirectory(prefix='workbench-gui-') as directory:
        root = tk.Tk()
        errors = []
        root.report_callback_exception = lambda *error: errors.append(error)
        app = App(root, Path(directory))
        def unexpected(title, message, **kwargs):
            raise AssertionError(f'{title}: {message}')
        def wait_until(condition, peak=None):
            deadline = time.monotonic() + 180
            while not condition():
                root.update()
                if peak is not None:
                    peak[0] = max(peak[0], len(app.scheduler.active()))
                if errors:
                    raise AssertionError(errors)
                if time.monotonic() > deadline:
                    raise AssertionError('Timed out waiting for GUI run')
                time.sleep(.02)
            root.update()
        def experiment(policy, scenario, workers=1, repeats=1):
            before = len(app.history.records)
            app.workers.set(str(workers))
            app.aging.set('0.25')
            app.repeats.set(str(repeats))
            app.scenario.set(scenario)
            app._demo(policy)
            peak = [0]
            expected = repeats * (3 if policy is None else 1)
            wait_until(lambda: not app.demo_active and not app.demo_loading and not app.experiment_queue, peak)
            assert len(app.history.records) == before + expected, app.experiment_status.cget('text')
            assert peak[0] <= workers
            records = app.history.records[before:]
            for record in records:
                assert all(j['wait'] >= 0 for j in record['jobs'])
            print(scenario, policy or 'all policies', workers, 'workers', expected, 'run(s)', 'peak', peak[0], flush=True)
            return records, peak[0]
        try:
            with patch('workbench.ui.messagebox.showerror', side_effect=unexpected), patch('workbench.ui.messagebox.showinfo', side_effect=unexpected):
                root.geometry('1000x800')
                root.update()
                assert app.canvas.winfo_height() >= 110, app.canvas.winfo_height()
                assert app.tree.winfo_height() >= 90, app.tree.winfo_height()
                def descendants(widget):
                    for child in widget.winfo_children():
                        yield child
                        yield from descendants(child)
                for widget in descendants(root):
                    if widget.winfo_class() == 'TButton' and widget.winfo_ismapped():
                        assert widget.winfo_rootx() + widget.winfo_width() <= root.winfo_rootx() + root.winfo_width(), widget.cget('text')
                root.geometry('1180x820')
                records, _ = experiment(None, 'Urgent arrival')
                for record in records:
                    order = sorted(record['jobs'], key=lambda job: job['start'])
                    index = next(i for i, job in enumerate(order) if job['name'] == 'URGENT thumbnail')
                    assert index == (5 if record['policy'] == 'FCFS' else 1), order
                experiment('FCFS', 'Urgent arrival', repeats=2)
                groups = app.history.groups()
                assert next(g for g in groups if g['scenario'] == 'Urgent arrival' and g['policy'] == 'FCFS')['runs'] == 3
                for workers in (1, 2, 4):
                    _, peak = experiment('FCFS', 'Concurrency', workers)
                    assert peak == workers, peak
                records, _ = experiment(None, 'Fairness stream')
                positions = {}
                for record in records:
                    jobs = sorted(record['jobs'], key=lambda job: job['start'])
                    positions[record['policy']] = next(i for i, job in enumerate(jobs) if job['name'] == 'Older normal batch')
                assert positions['Priority'] == 11, positions
                assert positions['Priority + aging'] < positions['Priority'], positions
                print('Older-job positions:', positions, flush=True)
                # User entry, queued cancellation, active cancellation and retry.
                app.running = False
                source = app.experiment_paths[0]
                queued = app.scheduler.enqueue('Cancel queued', source, Path(directory) / 'output')
                app._refresh()
                app.tree.selection_set(queued.id)
                app._cancel()
                assert queued.state == 'Cancelled'
                app.workers.set('2')
                a = app.scheduler.enqueue('Cancel active', source, Path(directory) / 'output')
                b = app.scheduler.enqueue('Sibling', source, Path(directory) / 'output')
                app._start()
                wait_until(lambda: a.state == 'Running' and b.state == 'Running')
                app.tree.selection_set(a.id)
                app._cancel()
                assert a.state == 'Cancelling'
                wait_until(lambda: a.state == 'Cancelled' and b.state == 'Completed')
                retry = app.scheduler.retry(a.id)
                wait_until(lambda: retry.state == 'Completed')
                assert retry.output != a.output
                # Corrupt-image failure remains visible after retry.
                bad_source = Path(directory) / 'corrupt'
                bad_source.mkdir()
                file = bad_source / 'photo.jpg'
                file.write_bytes(b'corrupt')
                failed = app.scheduler.enqueue('Failure demo', bad_source, Path(directory) / 'output')
                wait_until(lambda: failed.state == 'Failed')
                Image.new('RGB', (640, 480), 'red').save(file)
                retry = app.scheduler.retry(failed.id)
                wait_until(lambda: retry.state == 'Completed')
                assert failed.state == 'Failed' and failed.error
                with Image.open(next(retry.output.glob('*.png'))) as image:
                    image.verify()
                exported = Path(directory) / 'results.csv'
                app.history.export(exported)
                with exported.open() as stream:
                    assert len(list(csv.DictReader(stream))) == len(app.history.records)
                count = len(app.history.records)
                # Shutdown while four actual children are active.
                app.workers.set('4')
                app._configure()
                for i in range(4):
                    app.scheduler.enqueue(f'Shutdown {i}', source, Path(directory) / 'output')
                wait_until(lambda: len(app.scheduler.active()) == 4)
                app.close()
                assert not app.runner.alive and not app.runner.active_ids
                root = tk.Tk()
                app = App(root, Path(directory))
                assert len(app.history.records) == count
                print('VERIFIED: history reload/CSV, cancellation/retry, failures, four-child shutdown, no callback errors.', flush=True)
                if '--preview' in sys.argv:
                    root.mainloop()
        finally:
            if not app.closed:
                app.close()


if __name__ == '__main__':
    main()

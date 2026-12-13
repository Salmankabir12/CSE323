"""Exercise both real experiments through the Tk app. Run on a desktop session."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tempfile
import time
import tkinter as tk
from PIL import Image
from workbench.ui import App


def main():
    with tempfile.TemporaryDirectory(prefix='workbench-gui-') as directory:
        root = tk.Tk()
        errors = []
        root.report_callback_exception = lambda *error: errors.append(error)
        app = App(root, Path(directory))
        def wait_until(condition):
            deadline = time.monotonic() + 90
            while not condition():
                root.update()
                if errors:
                    raise AssertionError(errors)
                if time.monotonic() > deadline:
                    raise AssertionError('Timed out waiting for GUI run')
                time.sleep(.02)
            root.update()
        try:
            root.geometry('900x760')
            root.update()
            # Every queue control must remain reachable at the minimum width.
            def descendants(widget):
                for child in widget.winfo_children():
                    yield child
                    yield from descendants(child)
            for widget in descendants(root):
                if widget.winfo_class() == 'TButton' and widget.winfo_ismapped():
                    assert widget.winfo_rootx() + widget.winfo_width() <= root.winfo_rootx() + root.winfo_width(), widget.cget('text')
            root.geometry('1180x820')
            for policy in ('FCFS', 'Priority'):
                app._demo(policy)
                wait_until(lambda: policy in app.comparisons)
                jobs = app.comparisons[policy]
                order = sorted(jobs, key=lambda job: job.started)
                urgent_index = next(i for i, j in enumerate(order) if j.priority == 10)
                assert urgent_index == (5 if policy == 'FCFS' else 1), order
                assert all(j.state == 'Completed' for j in jobs)
                for job in jobs:
                    outputs = list(job.output.glob('*.png'))
                    assert len(outputs) == job.total
                    with Image.open(outputs[0]) as image:
                        image.verify()
                print(policy, 'order:', [j.name for j in order], flush=True)
                print(policy, 'urgent wait:', order[urgent_index].waiting, flush=True)
            assert not app.runner.alive
            # Fail and retry a real corrupt file while retaining the first attempt.
            source = Path(directory) / 'corrupt'
            source.mkdir()
            file = source / 'photo.jpg'
            file.write_bytes(b'corrupt')
            failed = app.scheduler.enqueue('Failure demo', source, Path(directory) / 'output')
            app._start()
            wait_until(lambda: failed.state == 'Failed')
            Image.new('RGB', (640, 480), 'red').save(file)
            retry = app.scheduler.retry(failed.id)
            wait_until(lambda: retry.state == 'Completed')
            assert failed.state == 'Failed' and failed.error
            assert retry.output != failed.output
            assert len(app.tree.get_children()) == 14
            print('VERIFIED: both real experiments, readable outputs, GUI failure/retry, no callback errors.', flush=True)
            if '--preview' in sys.argv:
                root.mainloop()
        finally:
            if not app.closed:
                app.close()
        assert not app.runner.alive


if __name__ == '__main__':
    main()

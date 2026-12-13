"""Start WorkBench OS from any working directory."""
import sys


def main():
    try:
        import tkinter as tk
        from workbench.ui import App
    except ImportError as error:
        print(f'Cannot start WorkBench OS: {error}\nUse a Python installation with Tk and install requirements.txt.', file=sys.stderr)
        return 1
    try:
        root = tk.Tk()
    except tk.TclError as error:
        print(f'Cannot open the desktop window: {error}\nRun from a desktop session with a working Tk installation.', file=sys.stderr)
        return 1
    App(root)
    root.mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())

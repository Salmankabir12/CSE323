"""Launch AppWatch for macOS."""
import sys


def main():
    if sys.platform != 'darwin':
        print('AppWatch desktop is designed and verified for macOS.', file=sys.stderr)
        return 1
    try:
        import tkinter as tk
        from appwatch.ui import AppWatch
    except ImportError as error:
        print(f'Cannot start AppWatch: {error}\nUse Python with Tk and install requirements.txt.', file=sys.stderr)
        return 1
    try:
        root = tk.Tk()
    except tk.TclError as error:
        print(f'Cannot open the Mac desktop window: {error}', file=sys.stderr)
        return 1
    AppWatch(root)
    root.mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())

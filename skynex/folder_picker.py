"""Show the Windows folder picker for the optional LeLab library."""
import sys
import tkinter as tk
from tkinter import filedialog

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    root=tk.Tk()
    root.withdraw()
    root.attributes('-topmost',True)
    try: print(filedialog.askdirectory(title='Chọn thư mục model LeLab',parent=root) or '')
    finally: root.destroy()

#!/usr/bin/env python3
"""The one way in. The program is in src/, what it knows in data/, what it makes in out/.
"python3 app-anatomy.py --help" lists the commands."""
import os
import sys

if sys.version_info < (3, 11):
    note = "App Anatomy needs Python 3.11 or newer: https://www.python.org/downloads/"
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, note, "App Anatomy", 0)
    sys.exit(note)

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "src"))

# Each part sets up its own guard as soon as it is imported: "ui" and "lookup" may do
# something that all others may not, so only the one that was asked for is imported.
if sys.argv[1:2] == ["ui"]:
    import ui as part
elif sys.argv[1:2] == ["lookup"]:
    del sys.argv[1]
    import lookup as part
elif sys.argv[1:2] == ["save"]:
    del sys.argv[1]
    import saving as part
else:
    import commands as part

sys.exit(part.main())

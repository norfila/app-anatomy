"""Double click on Windows: starts App Anatomy without a black window."""
import os
import runpy
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.argv = ["app-anatomy.py", "ui"]
os.chdir(root)
runpy.run_path(os.path.join(root, "app-anatomy.py"), run_name="__main__")

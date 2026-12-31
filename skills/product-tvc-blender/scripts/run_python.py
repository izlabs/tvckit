# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs a Python file of the project (motion.py, music.py, your own tools/*.py) so that it finds the skill's modules and the
project's own (motion.py, also from sim/). From the project folder:
python run_python.py motion.py [its own arguments]"""
import os
import subprocess
import sys
from pathlib import Path

if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
    sys.exit(__doc__)
here = str(Path(__file__).resolve().parent)
sys.exit(subprocess.run([sys.executable, "-X", "utf8", *sys.argv[1:]], env=dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, (here, os.getcwd(), os.environ.get("PYTHONPATH")))), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")).returncode)

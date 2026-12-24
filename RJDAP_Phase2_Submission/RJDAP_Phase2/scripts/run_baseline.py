import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
subprocess.run([sys.executable,str(root/'scripts/run_experiments.py'),'--scenario','baseline','--runs','1',*sys.argv[1:]],check=True)

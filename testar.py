#!/usr/bin/env python3
"""Roda os testes de todas as skills, cada uma em seu próprio processo."""
import subprocess, sys
from pathlib import Path

raiz = Path(__file__).parent
falhas = []
for s in sorted((raiz / "skills").iterdir()):
    if (s / "tests").is_dir():
        print(f"== {s.name}", flush=True)
        if subprocess.run([sys.executable, "-X", "utf8", "-m", "unittest", "discover", "-s", str(s / "tests")]).returncode:
            falhas.append(s.name)
print("Falharam: " + ", ".join(falhas) if falhas else "Tudo passou.")
sys.exit(bool(falhas))

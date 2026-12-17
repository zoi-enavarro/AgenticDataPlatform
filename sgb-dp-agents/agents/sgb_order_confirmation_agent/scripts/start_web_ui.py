"""Lokaler ADK Web UI runner für den SGB Order Confirmation Agent."""

import subprocess
import sys
from pathlib import Path

def main() -> None:
    agent_dir = Path(__file__).resolve().parent.parent

    print('============================================================')
    print('SGB Order Confirmation Agent — ADK Web UI')
    print('URL:            http://127.0.0.1:8000')
    print('Modell:         gemini-3.8-flash (Vertex AI eu / ssg-prj-agents-dev)')
    print('Credentials:    extern.daniel.rauser@sgb-smit.group')
    print('============================================================
')

    cmd = ['uv', 'run', 'adk', 'web', '.', '--port', '8000']
    sys.exit(subprocess.run(cmd, cwd=agent_dir).returncode)

if __name__ == '__main__':
    main()

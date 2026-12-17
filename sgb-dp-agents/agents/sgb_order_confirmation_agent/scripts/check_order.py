"""Lokaler Test runner für den SGB Order Confirmation Agent."""

import subprocess
import sys
from pathlib import Path

def main() -> None:
    order_id = sys.argv[1] if len(sys.argv) > 1 else '212074122'
    agent_dir = Path(__file__).resolve().parent.parent

    print('============================================================')
    print('SGB Order Confirmation Agent — Lokaler Test')
    print(f'Auftragsnummer: {order_id}')
    print('Modell:         gemini-3.8-flash (Vertex AI eu / ssg-prj-agents-dev)')
    print('Credentials:    extern.daniel.rauser@sgb-smit.group')
    print('============================================================
')

    cmd = ['uv', 'run', 'adk', 'run', '.', f'Bitte prüfe den Auftrag {order_id}']
    sys.exit(subprocess.run(cmd, cwd=agent_dir).returncode)

if __name__ == '__main__':
    main()

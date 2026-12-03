import json
import subprocess
import sys


def test_cli_persists_workflow_between_processes(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'lab.db'}"
    command = [sys.executable, "-m", "app.sagas", "--database-url", database_url]
    subprocess.run([*command, "init"], check=True, capture_output=True, text=True)
    started = subprocess.run([*command, "start", "RTR-101", "192.0.2.1"],
                             check=True, capture_output=True, text=True)
    result = json.loads(started.stdout)
    assert result["status"] == "COMPLETED"
    checked = subprocess.run([*command, "status", result["saga_id"]],
                             check=True, capture_output=True, text=True)
    assert json.loads(checked.stdout) == result

import csv
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def configure_server(a, folder, scenario, seed):
    loss = 0
    delay = 0

    if a.mode == 'simulation':
        if scenario == 'severe_loss':
            loss = .1
        elif scenario == 'delayed_acks':
            delay = 150

    cmd = [
        sys.executable, str(ROOT / 'src/server.py'),
        '--host', a.host,
        '--port', str(a.port),
        '--output', str(folder),
        '--seed', str(seed),
        '--loss', str(loss),
        '--delay-ms', str(delay)
    ]

    return cmd, loss, delay


def start_capture(a, folder, server_prefix, files):
    capture_log = (folder / 'tcpdump.log').open('w')
    files.append(capture_log)

    cmd = [
        'tcpdump', '-i', a.capture_interface,
        '-U', '-s', '0',
        '-w', str(folder / 'network.pcap'),
        'udp', 'port', str(a.port)
    ]

    capture = subprocess.Popen(
        server_prefix + cmd,
        stdout=capture_log,
        stderr=capture_log
    )

    time.sleep(.3)

    if capture.poll() is not None:
        raise RuntimeError('tcpdump failed to start')

    return capture


def start_server(folder, cmd, server_prefix, processes, files):
    server_out = (folder / 'server_console.txt').open('w')
    files.append(server_out)

    server = subprocess.Popen(
        server_prefix + cmd,
        stdout=server_out,
        stderr=server_out
    )

    processes.append(server)
    time.sleep(.12)

    return server


def wait_for_server(server, folder):
    if server.wait(timeout=125) != 0:
        raise RuntimeError(
            f'Server failed: {folder / "server_console.txt"}'
        )


def check_server_results(folder, scenario):
    summary = json.loads(
        (folder / 'server_summary.json').read_text()
    )

    ids = []

    with (folder / 'accepted_tasks.csv').open(newline='') as f:
        for row in csv.DictReader(f):
            ids.append(int(row['task_id']))

    assert summary['tasks_done'] == 1000
    assert summary['workers'] == 4
    assert set(ids) == set(range(1000))
    assert len(ids) == 1000

    if scenario == 'worker_crash':
        assert len(summary['stopped_workers']) == 3
        assert summary['reassigned_task_count'] > 0
        assert len(summary['timed_out_workers']) == 1
    else:
        assert len(summary['stopped_workers']) == 4

    if scenario == 'severe_loss':
        assert summary['duplicate_results_dropped'] > 0

    if scenario == 'delayed_acks':
        assert not summary['timed_out_workers']

    summary['accepted_unique_tasks'] = len(set(ids))

    return summary
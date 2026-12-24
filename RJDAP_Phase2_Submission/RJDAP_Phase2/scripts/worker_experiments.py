import csv
import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_events(path):
    rows = []

    for line in path.read_text().splitlines():
        stamp, _, message = line.partition(' ')

        try:
            rows.append((float(stamp), message))
        except ValueError:
            pass

    return rows


def worker_metrics(folder, kill_time):
    counts = Counter()
    rows = []

    for label in range(1, 5):
        events = read_events(folder / f'client_w{label}.log')

        join = next(
            ((t, int(m.split('=')[1]))
             for t, m in events if m.startswith('JOINED worker=')),
            None
        )

        if not join:
            raise AssertionError(f'Worker {label} never joined')

        joined, wid = join

        end = next(
            (t for t, m in events if m == 'STOP_RECEIVED'),
            None
        )

        if label == 1 and kill_time is not None:
            end = kill_time

        if end is None:
            raise AssertionError(f'Worker {label} did not stop cleanly')

        busy = 0
        local = Counter()
        in_progress = None

        for t, m in events:

            if m.startswith('COMPUTE_START task='):
                in_progress = t

            elif m.startswith('COMPUTED task='):
                match = re.match(
                    r'COMPUTED task=(\d+) compute_ms=([\d.]+)', m
                )

                task = int(match.group(1))
                busy += float(match.group(2))
                local[task] += 1
                in_progress = None

        if in_progress is not None:
            busy += max(0, (end - in_progress) * 1000)

        counts.update(local)
        total = max(0, (end - joined) * 1000)

        rows.append({
            'label': label,
            'worker_id': wid,
            'state': 'killed' if label == 1 and kill_time is not None else 'stopped',
            'completed_computations': sum(local.values()),
            'local_duplicate_executions': sum(v - 1 for v in local.values()),
            'worker_busy_time_ms': round(busy, 3),
            'worker_idle_time_ms': round(max(0, total - busy), 3)
        })

    with (folder / 'worker_metrics.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    return rows, sum(v - 1 for v in counts.values()), len(counts)


def start_workers(a, folder, loss, seed, client_prefix, processes, files):
    clients = []

    for label in range(1, 5):

        log = (folder / f'client_w{label}_console.txt').open('w')
        files.append(log)

        cmd = [
            sys.executable, str(ROOT / 'src/client.py'),
            '--host', a.host,
            '--port', str(a.port),
            '--label', str(label),
            '--output', str(folder),
            '--loss', str(loss),
            '--seed', str(seed * 10 + label)
        ]

        client = subprocess.Popen(
            client_prefix + cmd,
            stdout=log,
            stderr=log
        )

        clients.append(client)
        processes.append(client)

    return clients


def crash_worker(folder, clients, server):
    target = folder / 'client_w1.log'
    deadline = time.monotonic() + 15
    kill_time = None

    while time.monotonic() < deadline:

        if target.exists() and 'COMPUTE_START task=' in target.read_text():
            kill_time = time.time()
            clients[0].kill()
            clients[0].wait()
            break

        if server.poll() is not None:
            break

        time.sleep(.005)

    if kill_time is None:
        raise AssertionError('Could not kill worker 1 during execution')

    event = {
        'label': 1,
        'kill_epoch': kill_time,
        'method': 'hard kill via subprocess.kill()'
    }

    (folder / 'crash_event.json').write_text(
        json.dumps(event, indent=2)
    )

    return kill_time


def wait_for_workers(clients, scenario):

    for i, client in enumerate(clients):

        if scenario == 'worker_crash' and i == 0:
            continue

        if client.wait(timeout=8) != 0:
            raise RuntimeError(f'Client {i+1} failed')


def check_worker_results(folder, kill_time, scenario):

    rows, duplicate_exec, unique_jobs = worker_metrics(
        folder, kill_time
    )

    assert unique_jobs == 1000

    local_duplicates = 0
    total_idle_time = 0

    for row in rows:
        local_duplicates += row['local_duplicate_executions']
        total_idle_time += row['worker_idle_time_ms']

    assert local_duplicates == 0

    if scenario == 'baseline':
        assert duplicate_exec == 0

    return {
        'duplicate_executions': duplicate_exec,
        'unique_computed_tasks': unique_jobs,
        'worker_idle_time_ms': round(total_idle_time, 3),
        'local_duplicate_executions': local_duplicates
    }
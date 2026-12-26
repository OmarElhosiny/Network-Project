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
    events = []

    for line in path.read_text().splitlines():
        timestamp, _, message = line.partition(' ')

        try:
            events.append((float(timestamp), message))
        except ValueError:
            pass

    return events


def worker_metrics(folder, kill_time):
    all_tasks = Counter()
    rows = []

    for label in range(1, 5):
        events = read_events(folder / f'client_w{label}.log')

        join_time = None
        worker_id = None

        for timestamp, message in events:
            if message.startswith('JOINED worker='):
                join_time = timestamp
                worker_id = int(message.split('=')[1])
                break

        if join_time is None:
            raise AssertionError(f'Worker {label} never joined')

        end_time = None

        for timestamp, message in events:
            if message == 'STOP_RECEIVED':
                end_time = timestamp
                break

        if label == 1 and kill_time is not None:
            end_time = kill_time

        if end_time is None:
            raise AssertionError(f'Worker {label} did not stop cleanly')

        busy_time = 0
        worker_tasks = Counter()
        compute_start = None

        for timestamp, message in events:

            if message.startswith('COMPUTE_START task='):
                compute_start = timestamp

            elif message.startswith('COMPUTED task='):
                match = re.match(
                    r'COMPUTED task=(\d+) compute_ms=([\d.]+)', message
                )

                task_id = int(match.group(1))
                compute_time = float(match.group(2))

                busy_time += compute_time
                worker_tasks[task_id] += 1
                compute_start = None

        if compute_start is not None:
            busy_time += max(0, (end_time - compute_start) * 1000)

        all_tasks.update(worker_tasks)

        total_time = max(0, (end_time - join_time) * 1000)
        idle_time = max(0, total_time - busy_time)

        state = 'stopped'
        if label == 1 and kill_time is not None:
            state = 'killed'

        completed_tasks = sum(worker_tasks.values())

        local_duplicates = 0
        for count in worker_tasks.values():
            local_duplicates += count - 1

        rows.append({
            'label': label,
            'worker_id': worker_id,
            'state': state,
            'completed_computations': completed_tasks,
            'local_duplicate_executions': local_duplicates,
            'worker_busy_time_ms': round(busy_time, 3),
            'worker_idle_time_ms': round(idle_time, 3)
        })

    with (folder / 'worker_metrics.csv').open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    duplicate_executions = 0
    for count in all_tasks.values():
        duplicate_executions += count - 1

    unique_tasks = len(all_tasks)

    return rows, duplicate_executions, unique_tasks


def start_workers(a, folder, loss, seed, client_prefix, processes, files):
    args = a
    clients = []

    for label in range(1, 5):
        log = (folder / f'client_w{label}_console.txt').open('w')
        files.append(log)

        command = [
            sys.executable, str(ROOT / 'src/client.py'),
            '--host', args.host,
            '--port', str(args.port),
            '--label', str(label),
            '--output', str(folder),
            '--loss', str(loss),
            '--seed', str(seed * 10 + label)
        ]

        client = subprocess.Popen(
            client_prefix + command,
            stdout=log,
            stderr=log
        )

        clients.append(client)
        processes.append(client)

    return clients


def crash_worker(folder, clients, server):
    target_log = folder / 'client_w1.log'
    deadline = time.monotonic() + 15
    kill_time = None

    while time.monotonic() < deadline:

        if target_log.exists() and 'COMPUTE_START task=' in target_log.read_text():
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

    for index, client in enumerate(clients):

        if scenario == 'worker_crash' and index == 0:
            continue

        exit_code = client.wait(timeout=8)

        if exit_code != 0:
            raise RuntimeError(f'Client {index+1} failed')


def check_worker_results(folder, kill_time, scenario):

    rows, duplicate_executions, unique_tasks = worker_metrics(folder, kill_time)

    assert unique_tasks == 1000

    local_duplicates = 0
    total_idle_time = 0

    for row in rows:
        local_duplicates += row['local_duplicate_executions']
        total_idle_time += row['worker_idle_time_ms']

    assert local_duplicates == 0

    if scenario == 'baseline':
        assert duplicate_executions == 0

    return {
        'duplicate_executions': duplicate_executions,
        'unique_computed_tasks': unique_tasks,
        'worker_idle_time_ms': round(total_idle_time, 3),
        'local_duplicate_executions': local_duplicates
    }
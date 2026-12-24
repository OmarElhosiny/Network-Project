import argparse
import csv
import json
import platform
import shlex
import signal
import statistics
import subprocess
import sys
import time
from pathlib import Path

from server_experiments import (
    configure_server,
    start_capture,
    start_server,
    wait_for_server,
    check_server_results
)

from worker_experiments import (
    start_workers,
    crash_worker,
    wait_for_workers,
    check_worker_results
)

ROOT = Path(__file__).resolve().parents[1]

SCENARIOS = [
    'baseline',
    'worker_crash',
    'severe_loss',
    'delayed_acks'
]


def stop_all(processes):

    for p in processes:
        if p.poll() is None:
            p.terminate()

    for p in processes:

        try:
            p.wait(timeout=2)

        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def run_one(a, scenario, run):

    folder = Path(a.output).resolve() / scenario / f'run_{run:02}'
    folder.mkdir(parents=True, exist_ok=False)

    seed = a.seed + run

    server_prefix = shlex.split(a.server_prefix)
    client_prefix = shlex.split(a.client_prefix)

    cmd, loss, delay = configure_server(
        a, folder, scenario, seed
    )

    processes = []
    files = []
    kill_time = None
    capture = None

    try:

        if a.capture_interface:
            capture = start_capture(
                a, folder, server_prefix, files
            )

        server = start_server(
            folder, cmd, server_prefix, processes, files
        )

        clients = start_workers(
            a, folder, loss, seed,
            client_prefix, processes, files
        )

        if scenario == 'worker_crash':
            kill_time = crash_worker(folder, clients, server)

        wait_for_server(server, folder)
        wait_for_workers(clients, scenario)

        summary = check_server_results(folder, scenario)

        metrics = check_worker_results(
            folder, kill_time, scenario
        )

        summary.update(metrics)

        summary['scenario'] = scenario
        summary['run'] = run
        summary['mode'] = a.mode
        summary['seed'] = seed
        summary['acceptance'] = 'PASS'

        (folder / 'server_summary.json').write_text(
            json.dumps(summary, indent=2) + '\n'
        )

        environment = {
            'os': platform.platform(),
            'python': sys.version,
            'mode': a.mode,
            'seed': seed,
            'simulated_outbound_loss_probability': loss,
            'simulated_server_outbound_delay_ms': delay,
            'server_command': server_prefix + cmd,
            'kernel_capture_requested': bool(a.capture_interface)
        }

        (folder / 'environment.json').write_text(
            json.dumps(environment, indent=2)
        )

        print(
            f"{scenario} run {run}: PASS 1000/1000; "
            f"{summary['total_completion_time_s']:.3f}s; "
            f"reassign={summary['reassigned_task_count']}; "
            f"duplicate results={summary['duplicate_results_dropped']}",
            flush=True
        )

        return summary

    finally:

        stop_all(processes)

        if capture and capture.poll() is None:

            capture.send_signal(signal.SIGINT)

            try:
                capture.wait(timeout=5)

            except subprocess.TimeoutExpired:
                capture.kill()
                capture.wait()

        for f in files:
            f.close()


def aggregate(root):

    records = []

    for path in sorted(root.glob('*/run_*/server_summary.json')):

        summary = json.loads(path.read_text())

        if summary.get('acceptance') == 'PASS':
            records.append(summary)

    if not records:
        return

    fields = [
        'scenario',
        'run',
        'mode',
        'seed',
        'tasks_done',
        'accepted_unique_tasks',
        'workers',
        'total_completion_time_s',
        'reassigned_task_count',
        'duplicate_results_dropped',
        'duplicate_executions',
        'local_duplicate_executions',
        'worker_idle_time_ms',
        'dispatch_retransmissions',
        'packets_sent',
        'packets_received',
        'acceptance'
    ]

    with (root / 'measurements.csv').open('w', newline='') as f:

        w = csv.DictWriter(
            f,
            fieldnames=fields,
            extrasaction='ignore'
        )

        w.writeheader()
        w.writerows(records)

    fields = [
        'total_completion_time_s',
        'reassigned_task_count',
        'duplicate_results_dropped',
        'worker_idle_time_ms',
        'duplicate_executions'
    ]

    with (root / 'summary_statistics.csv').open('w', newline='') as f:

        w = csv.writer(f)

        w.writerow([
            'scenario',
            'mode',
            'runs',
            'metric',
            'minimum',
            'median',
            'maximum'
        ])

        for scenario in SCENARIOS:

            for mode in sorted({r['mode'] for r in records}):

                group = [
                    r for r in records
                    if r['scenario'] == scenario and r['mode'] == mode
                ]

                for metric in fields:

                    if group:

                        vals = [r[metric] for r in group]

                        w.writerow([
                            scenario,
                            mode,
                            len(group),
                            metric,
                            min(vals),
                            statistics.median(vals),
                            max(vals)
                        ])


def main():

    p = argparse.ArgumentParser()

    p.add_argument('--scenario', choices=SCENARIOS + ['all'], default='all')
    p.add_argument('--runs', type=int, default=5)

    p.add_argument(
        '--output',
        default=str(
            ROOT / 'results' /
            ('local_' + time.strftime('%Y%m%d_%H%M%S'))
        )
    )

    p.add_argument('--mode', choices=['simulation', 'netem'], default='simulation')
    p.add_argument('--seed', type=int, default=2026)
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=9999)
    p.add_argument('--server-prefix', default='')
    p.add_argument('--client-prefix', default='')
    p.add_argument('--capture-interface', default='')

    a = p.parse_args()

    root = Path(a.output).resolve()
    root.mkdir(parents=True, exist_ok=True)

    for scenario in SCENARIOS if a.scenario == 'all' else [a.scenario]:

        for run in range(1, a.runs + 1):

            run_one(a, scenario, run)
            aggregate(root)


if __name__ == '__main__':
    main()
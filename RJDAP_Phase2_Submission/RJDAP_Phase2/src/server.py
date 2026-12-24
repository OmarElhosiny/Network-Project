import argparse
import csv
import json
import logging
import socket
import time
from collections import deque
from pathlib import Path
from protocol import *
from transport import Transport, SocketTrace

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=9999)
    ap.add_argument('--tasks', type=int, default=1000)
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--window', type=int, default=16)
    ap.add_argument('--rto', type=float, default=.55)
    ap.add_argument('--heartbeat-timeout', type=float, default=1.2)
    ap.add_argument('--output', default='results/manual')
    ap.add_argument('--loss', type=float, default=0)
    ap.add_argument('--delay-ms', type=float, default=0)
    ap.add_argument('--seed', type=int, default=1)
    a = ap.parse_args()

    if a.workers < 1 or a.workers > 255:
        ap.error('Invalid ranges')

    if a.tasks <= 0 or a.window <= 0:
        ap.error('Invalid ranges')

    if not a.rto > 0 or not a.heartbeat_timeout > 0:
        ap.error('Invalid ranges')

    if not (0 <= a.loss < 1) or not a.delay_ms >= 0:
        ap.error('Invalid ranges')

    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        filename=out/'server.log',
        filemode='w',
        level=logging.INFO,
        format='%(created).6f %(message)s'
    )

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((a.host, a.port))
    sock.settimeout(.005)

    trace = SocketTrace(out)
    wire = Transport(sock, a.loss, a.delay_ms, a.seed, trace)

    workers = {}
    addresses = {}
    active = {}
    assigned = {}
    done = {}

    queue = deque(range(a.tasks))
    attempts = {}
    last_worker = {}
    reassignments = set()

    retransmissions = 0
    duplicates = 0
    stale = 0
    bad = 0

    start = None
    finish = None
    shutdown = None

    last_stop = 0
    stopped = set()

    ready_at = time.monotonic()

    def send(wid, mt, task=0, attempt=0, payload=b''):
        wire.send(
            workers[wid]['addr'],
            mt, wid, task, attempt, payload
        )

    def dispatch(wid, task):
        if task in last_worker and last_worker[task] != wid:
            reassignments.add(task)
            logging.info(
                'REASSIGN task=%d from=%d to=%d',
                task, last_worker[task], wid
            )

        last_worker[task] = wid

        attempt = attempts.get(task, 0) + 1
        attempts[task] = attempt

        if task not in assigned:
            assigned[task] = set()

        assigned[task].add((wid, attempt))

        active[task] = [
            wid,
            attempt,
            time.monotonic(),
            0
        ]

        workers[wid]['pending'].add(task)

        send(wid, DISPATCH, task, attempt, task_payload(task))

    def release(task):
        if task in active:
            wid = active[task][0]
            del active[task]
            workers[wid]['pending'].discard(task)

    def fill():
        for wid, w in workers.items():
            if not w['alive']:
                continue

            while len(w['pending']) < a.window and queue:
                task = queue.popleft()

                if task not in done and task not in active:
                    dispatch(wid, task)

    logging.info('LISTEN %s:%d', a.host, a.port)

    try:
        while True:
            now = time.monotonic()

            if now - ready_at > 120:
                raise TimeoutError('Session exceeded 120 seconds')

            try:
                data, addr = wire.receive()

                try:
                    mt, wid, task, attempt, payload, flags = decode(data)

                    if flags:
                        raise ValueError('Invalid control message')

                    if mt in (JOIN, HEARTBEAT, STOP_ACK):
                        if payload or task or attempt:
                            raise ValueError('Invalid control message')

                except ValueError:
                    bad += 1
                    continue

                if mt == JOIN and wid == 0:

                    if addr not in addresses and len(workers) < a.workers:
                        wid = len(workers) + 1
                        addresses[addr] = wid

                        workers[wid] = {
                            'addr': addr,
                            'seen': now,
                            'alive': True,
                            'pending': set(),
                            'count': 0
                        }

                        logging.info('REGISTER worker=%d', wid)

                    if addr in addresses:
                        wid = addresses[addr]
                        workers[wid]['seen'] = now
                        send(wid, JOIN_ACK)

                    if len(workers) == a.workers and start is None:
                        start = time.monotonic()

                elif wid in workers and addr == workers[wid]['addr']:

                    w = workers[wid]
                    w['seen'] = now

                    if mt == STOP_ACK and finish is not None:
                        stopped.add(wid)
                        logging.info('STOP_CONFIRMED worker=%d', wid)

                    elif mt == RESULT:

                        if (
                            task not in assigned
                            or (wid, attempt) not in assigned[task]
                            or len(payload) != ANSWER.size
                        ):
                            stale += 1
                            logging.info(
                                'INVALID_RESULT task=%d worker=%d attempt=%d',
                                task, wid, attempt
                            )
                            continue

                        if payload != calculate(task_payload(task)):
                            bad += 1
                            logging.info('BAD_RESULT task=%d', task)
                            continue

                        if task in done:
                            duplicates += 1
                            logging.info(
                                'DUPLICATE_RESULT_DROPPED task=%d worker=%d',
                                task, wid
                            )

                        else:
                            done[task] = (
                                wid,
                                attempt,
                                ANSWER.unpack(payload)[0],
                                time.time()
                            )

                            w['count'] += 1
                            release(task)

                            logging.info(
                                'RESULT_ACCEPTED task=%d worker=%d count=%d/%d',
                                task, wid, len(done), a.tasks
                            )

                        send(wid, ACK, task, attempt)

            except socket.timeout:
                pass

            except ConnectionResetError:
                pass

            now = time.monotonic()

            if start is not None and finish is None:

                for wid, w in workers.items():

                    if w['alive'] and now - w['seen'] > a.heartbeat_timeout:

                        w['alive'] = False

                        logging.info('WORKER_TIMEOUT worker=%d', wid)

                        for task in list(w['pending']):
                            release(task)
                            queue.appendleft(task)

                for task, record in list(active.items()):

                    wid = record[0]
                    attempt = record[1]
                    sent = record[2]
                    retries = record[3]

                    if now - sent >= a.rto:

                        other_worker = None

                        if retries >= 3:

                            for other, worker in workers.items():

                                if other != wid and worker['alive']:

                                    if len(worker['pending']) < a.window:
                                        other_worker = other
                                        break

                        if other_worker is not None:
                            release(task)
                            dispatch(other_worker, task)

                        else:
                            retransmissions += 1

                            logging.info(
                                'RETRANSMIT task=%d worker=%d attempt=%d',
                                task, wid, attempt
                            )

                            send(
                                wid,
                                DISPATCH,
                                task,
                                attempt,
                                task_payload(task)
                            )

                            active[task][2] = now
                            active[task][3] = retries + 1

                fill()

                if len(done) == a.tasks:
                    finish = time.monotonic()
                    shutdown = finish
                    logging.info('ALL_TASKS_DONE')

            if finish is not None:

                live = set()

                for wid, worker in workers.items():
                    if worker['alive']:
                        live.add(wid)

                if now - last_stop > .25:

                    for wid in sorted(live.difference(stopped)):
                        send(wid, STOP)

                    last_stop = now

                if live.issubset(stopped) and not wire.queue:
                    break

                if now - shutdown > 3:
                    break

        elapsed = finish - start

        worker_task_counts = {}
        timed_out_workers = []

        for wid, worker in workers.items():

            worker_task_counts[str(wid)] = worker['count']

            if not worker['alive']:
                timed_out_workers.append(wid)

        summary = {
            'tasks_total': a.tasks,
            'tasks_done': len(done),
            'workers': len(workers),
            'total_completion_time_s': round(elapsed, 6),
            'duplicate_results_dropped': duplicates,
            'reassigned_task_count': len(reassignments),
            'dispatch_retransmissions': retransmissions,
            'packets_sent': wire.tx,
            'packets_received': wire.rx,
            'simulated_drops_server': wire.dropped,
            'bad_packets_or_results': bad,
            'invalid_results': stale,
            'worker_task_counts': worker_task_counts,
            'timed_out_workers': timed_out_workers,
            'stopped_workers': sorted(stopped)
        }

        with (out/'accepted_tasks.csv').open('w', newline='') as f:

            writer = csv.writer(f)

            writer.writerow([
                'task_id',
                'worker_id',
                'attempt',
                'result',
                'accepted_epoch'
            ])

            for task in sorted(done):
                wid, attempt, value, stamp = done[task]

                writer.writerow([
                    task,
                    wid,
                    attempt,
                    value,
                    f'{stamp:.6f}'
                ])

        (out/'server_summary.json').write_text(
            json.dumps(summary, indent=2) + '\n'
        )

        print(json.dumps(summary, indent=2), flush=True)

    finally:
        trace.close()
        sock.close()

if __name__ == '__main__':
    main()
import argparse
import logging
import socket
import time
from pathlib import Path
from protocol import *
from transport import Transport

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=9999)
    parser.add_argument('--label', type=int, required=True)
    parser.add_argument('--output', default='results/manual')
    parser.add_argument('--compute-ms', type=float, default=2)
    parser.add_argument('--result-rto', type=float, default=.45)
    parser.add_argument('--loss', type=float, default=0)
    parser.add_argument('--seed', type=int, default=1)
    args = parser.parse_args()

    if args.result_rto <= 0 or args.compute_ms < 0 or not 0 <= args.loss < 1:
        parser.error('Invalid ranges')

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=output_dir/f'client_w{args.label}.log', filemode='w', level=logging.INFO, format='%(created).6f %(message)s')

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(.005)
    server_address = (socket.gethostbyname(args.host), args.port)
    transport = Transport(sock, args.loss, 0, args.seed)

    result_cache, pending_results = {}, {}
    reassembler = Reassembler()
    worker_id = 0
    last_join = last_heartbeat = 0
    session_start = time.monotonic()
    stop_time = None

    def send_to_server(message_type, task_id=0, attempt=0, payload=b''):
        transport.send(server_address, message_type, worker_id, task_id, attempt, payload)

    try:
        while True:
            now = time.monotonic()

            if now-session_start > 125:
                raise TimeoutError('Worker session exceeded 125 seconds')

            if stop_time is not None and now-stop_time > .85:
                logging.info('EXIT drops=%d', transport.dropped)
                break

            if worker_id == 0 and now-last_join >= .2:
                send_to_server(JOIN)
                last_join = now

            if worker_id != 0 and stop_time is None:
                if now-last_heartbeat >= .15:
                    send_to_server(HEARTBEAT)
                    last_heartbeat = now

                for task_id, task_info in list(pending_results.items()):
                    attempt, result, sent_time = task_info
                    if now-sent_time >= args.result_rto:
                        send_to_server(RESULT, task_id, attempt, result)
                        pending_results[task_id] = (attempt, result, now)
                        logging.info('RESULT_RETRANSMIT task=%d', task_id)

            try:
                data, source = transport.receive()
                if source != server_address:
                    continue

                try:
                    decoded_packet = decode(data)
                    message_type, received_worker_id, task_id, attempt, payload, flags = decoded_packet

                    if message_type == JOIN_ACK and not flags and not payload and received_worker_id:
                        if worker_id == 0:
                            worker_id = received_worker_id
                            logging.info('JOINED worker=%d', worker_id)
                        continue

                    if worker_id == 0 or received_worker_id != worker_id:
                        continue

                    complete_message = reassembler.accept(decoded_packet)
                    if complete_message is None:
                        continue

                    message_type, received_worker_id, task_id, attempt, payload, flags = complete_message

                    if message_type == STOP and not payload:
                        if stop_time is None:
                            stop_time = time.monotonic()
                            pending_results.clear()
                            logging.info('STOP_RECEIVED')
                        send_to_server(STOP_ACK)

                    elif message_type == DISPATCH and stop_time is None:
                        if task_id not in result_cache:
                            compute_start = time.monotonic()
                            logging.info('COMPUTE_START task=%d', task_id)
                            if args.compute_ms:
                                time.sleep(args.compute_ms/1000)
                            result_cache[task_id] = calculate(payload)
                            compute_duration = (time.monotonic()-compute_start)*1000
                            logging.info('COMPUTED task=%d compute_ms=%.6f', task_id, compute_duration)
                        else:
                            logging.info('CACHE_HIT task=%d', task_id)

                        result = result_cache[task_id]
                        send_to_server(RESULT, task_id, attempt, result)
                        pending_results[task_id] = (attempt, result, time.monotonic())

                    elif message_type == ACK and not payload:
                        if task_id in pending_results and pending_results[task_id][0] == attempt:
                            del pending_results[task_id]
                        logging.info('ACKED task=%d attempt=%d', task_id, attempt)

                except ValueError as error:
                    logging.info('BAD_PACKET error=%s', error)
            except socket.timeout:
                pass
    finally:
        sock.close()

if __name__ == '__main__':
    main()
CSE361 COMPUTER NETWORKS - PHASE 2
Project 2: RJDAP (Reliable Job Dispatch & Aggregation Protocol)

1. PROJECT STATUS

Phase 2 extends the supplied Phase 1 prototype by improving
task distribution, failure recovery and reliable communication
over UDP.

The project was tested using both Python simulation and Linux
Netem on Ubuntu WSL2.

All 20 simulation experiments and all 20 Linux Netem
experiments passed successfully.

Each scenario was repeated five times using 1000 tasks
and 4 workers.

2. REQUIREMENTS

Python 3.9+
matplotlib for generating graphs

For Linux Netem experiments:
- Ubuntu or a compatible WSL2 environment
- iproute2
- tcpdump
- Root privileges
- Network namespace support

3. QUICK START (WINDOWS)

Open PowerShell inside the RJDAP_Phase2 folder.

Run unit tests:
  python -m unittest discover -s tests -v

Run the baseline experiment:
  python scripts/run_baseline.py

Run all simulation experiments:
  python scripts/run_experiments.py --scenario all --runs 5

4. LINUX NETEM EXPERIMENTS

The final Linux Netem experiments were successfully
executed on Ubuntu WSL2.

Install the required tools:
  sudo apt update
  sudo apt install iproute2 tcpdump python3

Run the experiments from the native Linux filesystem
to avoid Windows filesystem I/O overhead.

If the script uses Windows line endings, create a Linux copy:
  sed 's/\r$//' scripts/run_netem.sh > scripts/run_netem_wsl.sh

Run all 20 experiments using a fresh output directory:
  sudo bash scripts/run_netem_wsl.sh results/my_netem 5

The experiments use:
- Baseline: No additional network impairment.
- Worker Crash: One worker process is terminated.
- Severe Loss: 10% packet loss on both network interfaces.
- Delayed ACKs: 150 ms delay on all server outbound packets.

The script captures UDP/IP traffic using tcpdump.

5. MANUAL BASELINE

Open five terminals in the project folder.

Server:
  python src/server.py --tasks 1000 --workers 4 --output results/manual

Workers:
  python src/client.py --label 1 --output results/manual
  python src/client.py --label 2 --output results/manual
  python src/client.py --label 3 --output results/manual
  python src/client.py --label 4 --output results/manual

6. PROJECT FILES

src/server.py
  Task distribution, result validation, retransmission,
  worker failure detection and task reassignment.

src/client.py
  Worker registration, heartbeats, task computation,
  result caching and acknowledgement handling.

src/protocol.py
  Packet format, CRC32, fragmentation and reassembly.

src/transport.py
  UDP communication and network simulation.

scripts/server_experiments.py
  Server configuration, execution and result validation.

scripts/worker_experiments.py
  Worker execution and performance metrics.

scripts/run_experiments.py
  Automated experiment execution.

scripts/run_netem.sh
  Linux Netem experiments and packet capture.

scripts/plot_results.py
  Performance graph generation.

tests/test_protocol.py
  Protocol unit tests.

7. FINAL RESULTS

Scenario       Passed  Median Time    Median Reassignments
Baseline       5/5     0.620 s        0
Worker Crash   5/5     1.247 s        16
Severe Loss    5/5     3.577 s        0
Delayed ACKs   5/5     2.477 s        0

All 20 Linux Netem runs accepted 1000 unique task results.
The severe-loss runs dropped a median of 109 duplicate results.
No duplicate task executions were recorded in these 20 runs.

8. RESULTS AND EVIDENCE

results/simulation/
  Previous simulation experiments.

results/netem_final/
  Final Linux Netem experiments.
  Server and worker logs.
  Network-interface PCAP files.
  Measurements and summary statistics.
  Completion time, reassignment, duplicate result
  and worker idle time graphs.

Generate graphs:
  python scripts/plot_results.py results/netem_final

9. LIMITATIONS

The server prevents duplicate result acceptance using Task ID.
This does not guarantee exactly-once computation in all
possible failure conditions.

The server stores its state in memory and does not support
recovery from a server crash. Encryption and authentication
are not implemented.
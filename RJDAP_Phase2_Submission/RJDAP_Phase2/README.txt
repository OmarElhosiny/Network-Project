CSE361 COMPUTER NETWORKS - PHASE 2
Project 2: RJDAP (Reliable Job Dispatch & Aggregation Protocol)

1. SUBMISSION STATUS
This is an extension of the supplied RJDAP Phase 1 standalone prototype.
The retained Proposal.pdf is the Phase 1 proposal; the updated Mini-RFC is
Mini_RFC_Phase2.pdf (sections 1-7). This is not a recovered copy of the team's
original source. Review and understand the implementation with your team.

The included 20 runs were actually executed locally over UDP sockets: five
repetitions of each of the four scenarios. Worker crash was a real process kill.
Loss and delay were applied by the Python send wrapper (simulation mode), NOT
by Linux tc netem. The test environment lacks NET_ADMIN and NET_RAW capabilities.
The socket-level PCAP files contain actual observed UDP application payloads
(DLT_USER0) at the server; they are NOT raw network-interface captures.
The Linux netem/capture script is provided for completing the required kernel
tests on a Linux VM. It has been syntax-checked but cannot be executed here.

2. REQUIREMENTS
Python 3.9+, standard library only for protocol and experiments.
Python matplotlib is optional for reproducing the plots (pip install matplotlib).
Linux netem tests additionally require root, iproute2, tcpdump and network
namespace support. Ubuntu/WSL2 with compatible kernel support or a Linux VM
can be used. Wireshark is useful for examining network.pcap.

3. QUICK START (Windows PowerShell)
Extract this ZIP. Open PowerShell in RJDAP_Phase2.
  py -m unittest discover -s tests -v
  py scripts/run_baseline.py
  py scripts/run_experiments.py --runs 5 --output results/my_simulation
  py scripts/plot_results.py results/my_simulation

On Linux use python3 instead of py. Without --output, a new timestamped
results/local_... directory is used. Choose a fresh output directory for repeat
runs; the runner refuses to overwrite an existing run folder.
The runner starts one server and four workers, validates each of 1000 unique
accepted task IDs and collects worker logs/metrics. Runs are seeded as 2026 +
run index; each client has a derived independent seed. Scheduling and wall time
can vary between runs. Default server port is UDP 9999.

4. REQUIRED LINUX NETEM RUNS (MANDATORY BEFORE FINAL SUBMISSION)
On an Ubuntu Linux VM:
  sudo apt update
  sudo apt install iproute2 tcpdump python3
  sudo bash scripts/run_netem.sh results/my_netem 5
  python3 scripts/plot_results.py results/my_netem

run_netem.sh creates isolated server/client network namespaces connected by
a veth pair. Both ends apply 10% egress loss for the severe-loss scenario.
During delayed ACKs the server egress alone has 150 ms delay (all outbound
packets, not only ACKs). Baseline and worker crash have no qdisc impairment.
The script captures actual UDP/IP traffic with tcpdump to network.pcap at
the server interface for every run, saves qdisc settings, then cleans up its
own namespaces on exit. Do not use a shared/production network for these tests.
Use a fresh output path. See NETEM_COMMANDS.txt for exact command patterns.
If the environment lacks network namespace/netem support, use a Linux VM.

5. MANUAL BASELINE (five terminals, same working directory)
  py src/server.py --tasks 1000 --workers 4 --output results/manual
  py src/client.py --label 1 --output results/manual
  py src/client.py --label 2 --output results/manual
  py src/client.py --label 3 --output results/manual
  py src/client.py --label 4 --output results/manual

Server begins assigning after registration of all four workers. Workers send
heartbeats, reassemble fragmented tasks, compute a deterministic result,
cache it, and retry until ACK or session completion. Server suppresses
duplicate accepted results and reassigns pending jobs after worker timeout.
Manual mode does not run the metric aggregation script, so use automated tests
for all submission measurements.

6. FILES AND EVIDENCE
src/protocol.py       Binary framing, CRC32, fragmentation/reassembly
src/transport.py      UDP send/receive, seeded test impairment, packet trace
src/server.py         Command Hub, dispatch window, timeouts, dedup, shutdown
src/client.py         Worker, registration, heartbeats, cache, result retry
scripts/run_experiments.py   One/all scenario(s), repeat and assert criteria
scripts/run_netem.sh         Linux namespace, tc netem and tcpdump automation
scripts/run_baseline.py      Quick one-run smoke test
scripts/plot_results.py      Recreates graphs
scripts/inspect_trace.py     Decodes USER0 socket-level PCAP
tests/test_protocol.py       Six framing/CRC/fragmentation tests
results/simulation/          20 complete executed local experiment folders
  measurements.csv           One row per run
  summary_statistics.csv     Minimum, median, maximum for every required metric
  */run_XX/server_summary.json, accepted_tasks.csv, worker_metrics.csv
  */run_XX/server.log, client_w1.log to client_w4.log
  */run_XX/socket_trace_user0.pcap, packet_events.csv
  */run_XX/environment.json, crash_event.json (crash runs)
  completion_time.png, reassigned_tasks.png, duplicate_results.png, worker_idle_time.png
results/unit_tests.txt       Actual protocol unit test output
results/experiment_console.txt Actual acceptance run output

To examine an ACK-loss/retransmission example (observed task 5 in loss run 1):
  py scripts/inspect_trace.py results/simulation/severe_loss/run_01/socket_trace_user0.pcap --task 5
The corresponding server.log shows the original ACK dropped by simulation,
a repeated TASK_RESULT, DUPLICATE_RESULT_DROPPED, and a fresh ACK.
The packet_events.csv file provides direction and peer metadata that USER0
does not encode.

7. ACCEPTANCE CRITERIA AND LIMITATIONS
All included simulation runs recorded 1000/1000 distinct accepted results.
All five baseline runs had zero duplicate computations. All crash runs
reassigned pending jobs after a worker timeout; all loss runs suppressed
duplicates. All delayed-ACK runs finished with all four live workers stopping.
The server validates returned arithmetic results and prevents double commits
using Task_ID; exactly-once acceptance does not imply exactly-once execution
across a crash and reassignment. Task and worker state are in memory; the hub
itself is not crash-tolerant. No encryption/authentication is implemented.
The actual Linux netem runs and network-interface PCAP files are outstanding.
The Phase 1 video link was not present in the supplied ZIP; add your team's
actual video link if still required. The Phase 3 report, presentation, Git
history, and final demo are outside this package.

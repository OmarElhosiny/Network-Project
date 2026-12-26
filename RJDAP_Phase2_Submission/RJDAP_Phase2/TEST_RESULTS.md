# Phase 2 Experimental Validation (Linux `tc netem` + `tcpdump`)

All 20 Linux `tc netem` runs (5 repetitions × 4 scenarios) passed over isolated
veth network namespaces (`10.201.0.1/24` ↔ `10.201.0.2/24`) with real `tcpdump`
interface captures (`results/netem_final/*/run_XX/network.pcap`). All 6 protocol
unit tests and all 20 cross-platform simulation runs (`results/simulation/`)
also passed.

| Scenario | Runs | Unique accepted tasks per run | Completion time min / median / max (s) | Reassigned tasks median | Duplicate results dropped median | Worker idle time median (ms) |
|---|---:|---:|---|---:|---:|---:|
| Baseline (LAN) | 5 | 1000 | 0.586 / 0.620 / 0.647 | 0 | 0 | 254.1 |
| Worker crash | 5 | 1000 | 1.243 / 1.247 / 1.254 | 16 | 0 | 1543.3 |
| Severe loss (10%) | 5 | 1000 | 3.379 / 3.577 / 4.187 | 0 | 109 | 11902.9 |
| Delayed ACKs (150 ms) | 5 | 1000 | 2.476 / 2.477 / 2.481 | 0 | 0 | 7700.1 |

## Observations
- **Baseline:** All 1,000 tasks complete in ~0.62 s median with zero duplicate executions and zero reassignments.
- **Worker crash:** Hard-killing Worker 1 triggers the 1.2 s heartbeat liveness timeout; all 16 in-flight tasks are requeued and reassigned to Workers 2–4, completing 100% of tasks in ~1.25 s.
- **Severe loss (10%):** Lost `TASK_DISPATCH` fragments and lost `ACK_RESULT` packets trigger retransmissions and raise worker idle time. The Command Hub's accepted-task ledger safely suppresses duplicate results (median 109 dropped per run, range 101–114) with zero double commits.
- **Delayed ACKs (150 ms):** Server outbound packets experience 150 ms `tc netem` delay. Because the worker result RTO (450 ms) exceeds the RTT and each worker holds a 16-slot dispatch window, all 4 workers complete cleanly in ~2.48 s with zero timeouts.

See `results/netem_final/summary_statistics.csv` for full min/median/max ranges, `results/netem_final/*/netem_qdisc.txt` for verified kernel qdisc configurations, and `results/netem_final/*/run_XX/network.pcap` for Wireshark-compatible captures.

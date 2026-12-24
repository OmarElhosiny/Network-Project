# Phase 2 local validation

20 of 20 runs passed over real UDP sockets with local simulation of 10% egress
loss and 150 ms server egress delay. The worker-crash runs hard-killed a real
worker process. The 6 protocol unit tests passed.

| Scenario | Runs | Unique accepted tasks per run | Completion time min / median / max (s) | Reassigned tasks median | Duplicate results dropped median |
|---|---:|---:|---|---:|---:|
| Baseline | 5 | 1000 | 0.585 / 0.592 / 0.666 | 0 | 0 |
| Worker crash | 5 | 1000 | 1.220 / 1.241 / 1.244 | 16 | 0 |
| 10% loss | 5 | 1000 | 3.338 / 3.413 / 3.849 | 0 | 110 |
| 150 ms delay | 5 | 1000 | 2.513 / 2.534 / 2.554 | 0 | 0 |

In the crash scenario, the detection timeout accounts for most of the extra
duration. Under loss, missing fragments and lost ACKs lead to retransmissions
and larger waiting time; the hub ignores repeated valid results. The delayed
case is slower because server outbound packets are queued for 150 ms. The
16-slot-per-worker dispatch window prevents a full 150 ms wait per individual job.
Variation is caused by loss sequence, CPU scheduling, and UDP arrival order.

See results/simulation/summary_statistics.csv for exact ranges and idle-time
metrics. These results are simulation-mode measurements, not netem evidence.
Run the included Linux script to collect real network-condition tests and
tcpdump captures for the grading requirement.

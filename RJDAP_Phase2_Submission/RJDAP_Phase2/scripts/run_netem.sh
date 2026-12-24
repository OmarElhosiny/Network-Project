#!/usr/bin/env bash
set -euo pipefail
if [[ $(id -u) != 0 ]]; then
    echo "Run with sudo on a Linux VM with iproute2 and tcpdump."
    exit 1
fi
for cmd in ip tc tcpdump python3; do
    command -v "$cmd" >/dev/null || { echo "Missing required command: $cmd"; exit 1; }
done
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUTPUT="${1:-$ROOT/results/netem}"
RUNS="${2:-5}"
mkdir -p "$OUTPUT"
OUTPUT="$(cd "$OUTPUT" && pwd)"
S="rjdap-s-$$"
C="rjdap-c-$$"
SV="rjs$$"
CV="rjc$$"
cleanup() {
    ip netns del "$S" 2>/dev/null || true
    ip netns del "$C" 2>/dev/null || true
    ip link del "$SV" 2>/dev/null || true
}
trap cleanup EXIT
ip netns add "$S"
ip netns add "$C"
ip link add "$SV" type veth peer name "$CV"
ip link set "$SV" netns "$S"
ip link set "$CV" netns "$C"
ip -n "$S" link set lo up
ip -n "$C" link set lo up
ip -n "$S" addr add 10.201.0.1/24 dev "$SV"
ip -n "$C" addr add 10.201.0.2/24 dev "$CV"
ip -n "$S" link set "$SV" up
ip -n "$C" link set "$CV" up
for SCENARIO in baseline worker_crash severe_loss delayed_acks; do
    ip netns exec "$S" tc qdisc del dev "$SV" root 2>/dev/null || true
    ip netns exec "$C" tc qdisc del dev "$CV" root 2>/dev/null || true
    if [[ "$SCENARIO" == severe_loss ]]; then
        ip netns exec "$S" tc qdisc add dev "$SV" root netem loss 10%
        ip netns exec "$C" tc qdisc add dev "$CV" root netem loss 10%
    elif [[ "$SCENARIO" == delayed_acks ]]; then
        ip netns exec "$S" tc qdisc add dev "$SV" root netem delay 150ms
    fi
    mkdir -p "$OUTPUT/$SCENARIO"
    {
        echo "Server egress:"
        ip netns exec "$S" tc qdisc show dev "$SV"
        echo "Client egress:"
        ip netns exec "$C" tc qdisc show dev "$CV"
    } > "$OUTPUT/$SCENARIO/netem_qdisc.txt"
    python3 "$ROOT/scripts/run_experiments.py" --mode netem --scenario "$SCENARIO" --runs "$RUNS" --output "$OUTPUT" --host 10.201.0.1 --server-prefix "ip netns exec $S" --client-prefix "ip netns exec $C" --capture-interface "$SV"
done
echo "Finished Linux netem experiments: $OUTPUT"

#!/usr/bin/env bash
# Run on .50: TopoNode state plus ping loss since a given UTC time (default: last event).
NS=clab-mrc-srv6-2plane
SINCE=${1:-$(tail -1 /tmp/mrc-events.log | cut -c1-19)}
kubectl -n $NS get toponodes.core.eda.nokia.com -o wide 2>/dev/null
kubectl -n $NS get deviations.core.eda.nokia.com --no-headers 2>/dev/null | wc -l | sed 's/^/deviations: /'
kubectl -n eda-system get transactionresults.core.eda.nokia.com --sort-by=.metadata.creationTimestamp 2>/dev/null | tail -3
echo "pings since $SINCE"
for f in /tmp/mrc-ping-*.log; do
  n=$(basename "$f" .log)
  awk -v s="$SINCE" -v n="$n" '
    substr($0,1,19) >= s {
      if ($0 ~ /bytes from/) ok++
      else if ($0 ~ /no answer|unreachable/) bad++
    }
    END { printf "  %-22s replies=%d lost=%d\n", n, ok, bad }' "$f"
done

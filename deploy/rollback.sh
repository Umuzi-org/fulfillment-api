#!/bin/sh
set -eu

namespace="${NAMESPACE:-fulfilment}"

for deployment in gateway frontend accounts inventory orders; do
  kubectl -n "$namespace" rollout undo "deployment/$deployment"
  kubectl -n "$namespace" rollout status "deployment/$deployment"
done

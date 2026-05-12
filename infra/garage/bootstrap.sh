#!/bin/sh
set -eu

GARAGE_BIN="${GARAGE_BIN:-/garage}"
GARAGE_CONFIG="${GARAGE_CONFIG:-/etc/garage.toml}"
GARAGE_ZONE="${GARAGE_ZONE:-dc1}"
GARAGE_CAPACITY="${GARAGE_CAPACITY:-1G}"
GARAGE_KEY_NAME="${GARAGE_KEY_NAME:-novabanner}"
GARAGE_ACCESS_KEY_ID="${GARAGE_ACCESS_KEY_ID:-GK0A1B2C3D4E5F60718293A4BC}"
GARAGE_SECRET_ACCESS_KEY="${GARAGE_SECRET_ACCESS_KEY:-0f1e2d3c4b5a69788796a5b4c3d2e1f00112233445566778899aabbccddeeff0}"
GARAGE_BUCKET_NAME="${GARAGE_BUCKET_NAME:-novabanner}"

run_garage() {
  "${GARAGE_BIN}" -c "${GARAGE_CONFIG}" "$@"
}

wait_for_garage() {
  attempts=0
  until run_garage status >/tmp/garage-status.txt 2>/tmp/garage-status.err; do
    attempts=$((attempts + 1))
    if [ "$attempts" -gt 90 ]; then
      echo "garage-init: Garage is not reachable"
      cat /tmp/garage-status.err || true
      exit 1
    fi
    sleep 2
  done
}

extract_node_id() {
  awk '
    {
      if (match($0, /[0-9a-f]{16,}/)) {
        print substr($0, RSTART, RLENGTH)
        exit
      }
    }
  ' /tmp/garage-status.txt
}

ensure_layout() {
  if grep -q "NO ROLE ASSIGNED" /tmp/garage-status.txt; then
    node_id="$(extract_node_id || true)"
    if [ -z "$node_id" ]; then
      echo "garage-init: failed to detect node id for layout assignment"
      cat /tmp/garage-status.txt || true
      exit 1
    fi

    echo "garage-init: assigning node ${node_id}"
    run_garage layout assign -z "${GARAGE_ZONE}" -c "${GARAGE_CAPACITY}" "${node_id}"
  fi

  layout_output="$(run_garage layout show 2>/tmp/garage-layout-show.err || true)"
  apply_version="$(printf "%s\n" "$layout_output" | awk '/garage layout apply --version/ {print $NF; exit}')"

  if [ -n "$apply_version" ]; then
    echo "garage-init: applying layout version ${apply_version}"
    run_garage layout apply --version "${apply_version}"
    sleep 2
  fi
}

ensure_key() {
  attempts=0
  while true; do
    if run_garage key info "${GARAGE_ACCESS_KEY_ID}" >/tmp/garage-key-info.txt 2>/tmp/garage-key-info.err; then
      return
    fi

    if run_garage key import --yes -n "${GARAGE_KEY_NAME}" "${GARAGE_ACCESS_KEY_ID}" "${GARAGE_SECRET_ACCESS_KEY}" >/tmp/garage-key-import.txt 2>/tmp/garage-key-import.err; then
      return
    fi

    attempts=$((attempts + 1))
    if [ "$attempts" -gt 45 ]; then
      echo "garage-init: failed to import key"
      cat /tmp/garage-key-import.err || true
      exit 1
    fi
    sleep 2
  done
}

ensure_bucket_and_permissions() {
  attempts=0
  while true; do
    run_garage bucket create "${GARAGE_BUCKET_NAME}" >/tmp/garage-bucket-create.txt 2>/tmp/garage-bucket-create.err || true

    if run_garage bucket allow --read --write --owner "${GARAGE_BUCKET_NAME}" --key "${GARAGE_ACCESS_KEY_ID}" >/tmp/garage-bucket-allow.txt 2>/tmp/garage-bucket-allow.err; then
      return
    fi

    attempts=$((attempts + 1))
    if [ "$attempts" -gt 45 ]; then
      echo "garage-init: failed to configure bucket permissions"
      cat /tmp/garage-bucket-allow.err || true
      exit 1
    fi
    sleep 2
  done
}

main() {
  wait_for_garage
  ensure_layout
  ensure_key
  ensure_bucket_and_permissions
  echo "garage-init: completed"
}

main

#!/bin/bash
# Started by user 'agent' via: sudo -n -u arehman <gateway-dir>/run.sh
# Runs the gateway as arehman. stderr goes to a private log, never to Claude.
set -eu
umask 077
cd <gateway-dir>
mkdir -p "$HOME/.vb-gateway"
exec 2>>"$HOME/.vb-gateway/stderr.log"
exec ~/virtuoso-bridge-lite/.venv/bin/python -I <gateway-dir>/gateway.py

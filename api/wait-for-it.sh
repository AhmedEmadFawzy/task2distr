#!/usr/bin/env bash
# wait-for-it.sh — wait until a TCP host:port is available
# Usage: wait-for-it.sh host:port [-- command args]

WAITFORIT_cmdname=${0##*/}
WAITFORIT_timeout=60
WAITFORIT_quiet=0
WAITFORIT_host=""
WAITFORIT_port=""

echoerr() { if [[ $WAITFORIT_quiet -ne 1 ]]; then echo "$@" 1>&2; fi }

usage() {
    cat << USAGE >&2
Usage:
    $WAITFORIT_cmdname host:port [-t timeout] [-- command args]
    -t TIMEOUT  Timeout in seconds (default $WAITFORIT_timeout)
    -- COMMAND  Execute command after the test finishes
USAGE
    exit 1
}

wait_for() {
    local start_ts=$(date +%s)
    while :
    do
        (echo > /dev/tcp/$WAITFORIT_host/$WAITFORIT_port) >/dev/null 2>&1
        result=$?
        if [[ $result -eq 0 ]]; then
            local end_ts=$(date +%s)
            echoerr "$WAITFORIT_cmdname: $WAITFORIT_host:$WAITFORIT_port is available after $((end_ts - start_ts)) seconds"
            break
        fi
        echoerr "$WAITFORIT_cmdname: waiting for $WAITFORIT_host:$WAITFORIT_port..."
        sleep 1
        local cur_ts=$(date +%s)
        if [[ $(( cur_ts - start_ts )) -ge $WAITFORIT_timeout ]]; then
            echoerr "$WAITFORIT_cmdname: timeout after $WAITFORIT_timeout seconds"
            exit 1
        fi
    done
    return $result
}

# Parse arguments
while [[ $# -gt 0 ]]
do
    case "$1" in
        *:* )
        WAITFORIT_hostport=(${1//:/ })
        WAITFORIT_host=${WAITFORIT_hostport[0]}
        WAITFORIT_port=${WAITFORIT_hostport[1]}
        shift 1
        ;;
        -t)
        WAITFORIT_timeout="$2"
        shift 2
        ;;
        --)
        shift
        break
        ;;
        *)
        echoerr "Unknown argument: $1"
        usage
        ;;
    esac
done

if [[ "$WAITFORIT_host" == "" || "$WAITFORIT_port" == "" ]]; then
    echoerr "Error: host and port are required"
    usage
fi

wait_for

if [[ $# -gt 0 ]]; then
    exec "$@"
fi

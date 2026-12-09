#!/bin/sh
set -eu

case "${MAX_FILE_SIZE:-}" in
    ''|*[!0-9]*)
        echo "MAX_FILE_SIZE must be a positive integer number of bytes" >&2
        exit 1
        ;;
esac

request_limit=$(awk -v file_limit="$MAX_FILE_SIZE" 'BEGIN {
    if (file_limit < 1 || file_limit > 9007199253693951) {
        exit 1
    }
    printf "%.0f", file_limit + 1048576
}') || {
    echo "MAX_FILE_SIZE is outside the supported range" >&2
    exit 1
}

sed "s/@MAX_REQUEST_SIZE@/$request_limit/" \
    /etc/nginx/default.conf.template \
    > /etc/nginx/conf.d/default.conf

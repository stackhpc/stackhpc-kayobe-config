#!/bin/bash

set +o errexit

copy_logs() {
    LOG_DIR=${LOG_DIR:-/tmp/logs}
    mkdir -p "${LOG_DIR}"
    mkdir -p "${LOG_DIR}/kolla"
    cp -rL /var/log/kolla "${LOG_DIR}/"

    # Rename files to .txt; this is so that when displayed via
    # logs.openstack.org clicking results in the browser shows the
    # files, rather than trying to send it to another app or make you
    # download it, etc.
    for f in $(find "${LOG_DIR}/kolla" -name "*.log"); do
        mv "$f" "${f/.log/.txt}"
    done

    chmod -R 777 "${LOG_DIR}/kolla"
    du -sm "${LOG_DIR}/kolla"
}

copy_logs
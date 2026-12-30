#!/bin/sh
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation
# SPDX-License-Identifier: MIT

# Install the required packages and run all tests in a disposable
# Debian/Ubuntu container. See "Run tests in a container" in README.md.
#
# Usage: run-in-container.sh [<gcc-major-version>|newest]

set -eu

version=${1:-}
source_dir=$(dirname "$(dirname "$(readlink -f "$0")")")
work_dir=/tmp/esstra
bin_dir=/tmp/bin

if [ ! -e /.dockerenv ] && [ ! -e /run/.containerenv ]; then
    echo "$0: run this script in a container" >&2
    exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get -qq -o Acquire::Retries=3 update

if [ "$version" = newest ]; then
    version=$(apt-cache pkgnames gcc- |
              sed -n 's/^gcc-\([0-9]*\)-plugin-dev$/\1/p' | sort -n | tail -1)
elif [ -z "$version" ]; then
    version=$(apt-cache depends gcc | sed -n 's/.*Depends: gcc-\([0-9]*\)$/\1/p')
fi

apt-get -qq -o Acquire::Retries=3 install --no-install-recommends \
    "gcc-$version" "g++-$version" "gcc-$version-plugin-dev" \
    make perl python3 python3-pytest python3-yaml >/dev/null

# Use the specified version as gcc and g++
mkdir "$bin_dir"
ln -s "/usr/bin/gcc-$version" "$bin_dir/gcc"
ln -s "/usr/bin/g++-$version" "$bin_dir/g++"
PATH=$bin_dir:$PATH
export PATH
gcc --version

# Run the tests in a copy as an unprivileged user
useradd --create-home tester
cp -R "$source_dir" "$work_dir"
chown -R tester "$work_dir"
cd "$work_dir"
exec setpriv --reuid=tester --regid=tester --init-groups \
    env HOME=/home/tester python3 -m pytest -v tests

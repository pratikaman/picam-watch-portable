#!/bin/sh
# Runs as the SSH account, in an application-only directory.
set -eu
PATH="/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:$PATH"
export PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
cd "$HOME/.local/share/picam-watch-server"
chmod 700 .
umask 077

run_model() {
    case "$(cat engine)" in
        docker)
            exec docker run --rm -i --init --network=none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=32m \
                --cap-drop ALL --security-opt no-new-privileges --pids-limit 96 picam-watch:portable ;;
        native) exec ./venv/bin/python -I -u detector.py ;;
        *) exit 2 ;;
    esac
}

if [ "$1" = run ]; then run_model; fi
test "$1" = install
backend=$2
if [ "$backend" = auto ]; then
    if docker info >/dev/null 2>&1; then backend=docker; else backend=native; fi
fi
if [ "$backend" = docker ]; then
    echo "Building the detector in Docker..."
    chmod 644 requirements.txt
    # Stream an explicit build context. Never include authorized keys or camera settings.
    tar -cf - Dockerfile detector.zip detector.py requirements.txt unpack.py | docker build -t picam-watch:portable -
elif [ "$backend" = native ]; then
    py=''
    for candidate in python3.12 python3.13 python3.11 python3.14 python3; do
        if "$candidate" -c 'import sys; assert (3,11)<=sys.version_info[:2]<=(3,14)' 2>/dev/null; then
            py=$candidate
            break
        fi
    done
    if [ -z "$py" ]; then
        echo 'Install Docker or Python 3.11–3.14 with venv on the server.' >&2
        exit 2
    fi
    echo "Installing detector in an isolated $py environment..."
    "$py" -m venv venv
    ./venv/bin/python -m pip --isolated install --require-hashes --only-binary=:all: -r installer.txt
    ./venv/bin/python -m pip --isolated install --require-hashes --only-binary=:all: -r requirements.txt
    ./venv/bin/python unpack.py
    ./venv/bin/python -I detector.py </dev/null
else
    exit 2
fi
printf '%s\n' "$backend" >engine
if [ -f camera.pub ]; then
    key=$(awk 'NR==1 && $1=="ssh-ed25519" && $2 ~ /^[A-Za-z0-9+\/=]+$/ {print $2}' camera.pub)
    test -n "$key"
    mkdir -p "$HOME/.ssh"
    file="$HOME/.ssh/authorized_keys"
    touch "$file"
    chmod 600 "$file"
    if ! grep -Fq " $key " "$file"; then
        # shellcheck disable=SC2016
        printf '\nrestrict,command="sh \"$HOME/.local/share/picam-watch-server/server.sh\" run" ssh-ed25519 %s picam-watch\n' "$key" >>"$file"
    fi
fi
echo "Detector ready ($backend)."

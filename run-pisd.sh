#!/usr/bin/env bash
# Operator-run update and launch; never a background updater or motor authorizer.
set -euo pipefail

run_pisd() {
    fail() { printf 'PiSD: %s\n' "$*" >&2; exit 1; }
    [[ $# -eq 0 || ( $# -eq 1 && $1 == --experimental-physical-overlay ) ]] || fail 'Usage: bash run-pisd.sh [--experimental-physical-overlay]'
    local root origin target before
    root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
    cd -- "$root"
    [[ $(git rev-parse --show-toplevel) == "$root" ]] || fail 'Run the script from its PiDrive repository.'
    origin=$(git config --get remote.origin.url)
    case "$origin" in
        https://github.com/henrywork059/PiDrive|https://github.com/henrywork059/PiDrive.git|git@github.com:henrywork059/PiDrive.git|ssh://git@github.com/henrywork059/PiDrive.git) ;;
        *) fail 'origin is not the canonical PiDrive GitHub repository.' ;;
    esac
    command -v flock >/dev/null && command -v ss >/dev/null && command -v pgrep >/dev/null || fail 'Required Linux commands: flock, ss, pgrep.'
    exec 9>"$(git rev-parse --git-path pisd-launch.lock)"
    flock -n 9 || fail 'Another PiSD launcher is running.'
    check_stopped() {
        local p rc listeners
        if p=$(pgrep -f '(^|[[:space:]/])(PiSD\.py|server\.py|run_pibooter\.py)([[:space:]]|$)'); then
            printf 'Existing runtime PID(s): %s\n' "$p" >&2
            fail 'Stop the existing runtime manually before updating.'
        else
            rc=$?
            [[ $rc -eq 1 ]] || fail 'Cannot inspect running processes.'
        fi
        listeners=$(ss -H -ltn 'sport = :5050') || fail 'Cannot inspect port 5050.'
        [[ -z $listeners ]] || fail 'Port 5050 is already occupied.'
    }
    check_stopped
    printf 'PiSD: operator-run startup; keep motor power isolated and supervise the Pi.\n'
    [[ -z $(git status --porcelain --untracked-files=no) ]] || fail 'Tracked local changes exist; preserve them before updating.'
    before=$(git hash-object -- run-pisd.sh)
    GIT_TERMINAL_PROMPT=0 git fetch origin refs/heads/main:refs/remotes/origin/main
    target=$(git rev-parse --verify refs/remotes/origin/main^{commit})
    git merge-base --is-ancestor HEAD "$target" || fail 'Current checkout contains commits outside origin/main; no reset performed.'
    if git show-ref --verify --quiet refs/heads/main; then
        git merge-base --is-ancestor refs/heads/main "$target" || fail 'Local main diverged; no reset performed.'
        git switch --no-overwrite-ignore main
    else
        git switch --no-overwrite-ignore -c main --track origin/main
    fi
    git merge --ff-only --no-overwrite-ignore "$target"
    [[ $(git rev-parse HEAD) == "$target" ]] || fail 'Checkout does not equal fetched main.'
    [[ -z $(git status --porcelain --untracked-files=no) ]] || fail 'Tracked source differs from HEAD.'
    [[ -z $(git ls-files --others --exclude-standard -- PiSD/pisd PiSD/PiSD.py) ]] || fail 'Untracked PiSD source files found.'
    if [[ $(git hash-object -- run-pisd.sh) != "$before" ]]; then
        [[ ${_PISD_LAUNCH_REEXEC:-0} == 0 ]] || fail 'Launcher changed again during update; retry when main is settled.'
        printf 'PiSD: launcher updated; restarting launcher checks automatically.\n'
        exec 9>&-
        _PISD_LAUNCH_REEXEC=1 exec bash "$root/run-pisd.sh" "$@"
    fi
    check_stopped
    printf 'Component: PiSD\nCheckout: %s\nCommit: %s\nPython: %s\n' "$root/PiSD" "$target" "$(command -v python3)"
    cd PiSD
    exec python3 -u PiSD.py --hardware --report-ready "$@"
}

run_pisd "$@"

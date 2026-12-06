#!/usr/bin/env bash
set -euo pipefail

: "${GITHUB_OUTPUT:?GITHUB_OUTPUT must point to the workflow output file}"

remote_main() {
  local ref
  ref=$(git ls-remote --exit-code origin refs/heads/main) || return
  printf '%s\n' "${ref%%$'\t'*}"
}

skip_edition() {
  printf '::notice::Skipped publication because main advanced from %s to %s.\n' "$1" "$2"
}

base=$(git rev-parse HEAD)
remote=$(remote_main)
if [[ "$remote" != "$base" ]]; then
  skip_edition "$base" "$remote"
  exit 0
fi

if git diff --cached --quiet; then
  edition="$base"
else
  diff_status=$?
  if [[ "$diff_status" != 1 ]]; then exit "$diff_status"; fi

  if [[ -f data/refresh.json ]]; then git add -- data/refresh.json; fi
  git -c user.name='github-actions[bot]' \
      -c user.email='41898282+github-actions[bot]@users.noreply.github.com' \
      commit -m 'Refresh newsroom and hiring sources'
  edition=$(git rev-parse HEAD)

  if push_log=$(LC_ALL=C git push --porcelain origin HEAD:refs/heads/main 2>&1); then
    printf '%s\n' "$push_log"
  else
    push_status=$?
    printf '%s\n' "$push_log" >&2
    # A concurrent branch update is the only push rejection that supersedes this edition.
    case "$push_log" in
      *$'\t[rejected] (fetch first)'*|*$'\t[rejected] (non-fast-forward)'*|\
      *$'\t[remote rejected] (incorrect old value provided)'*)
        remote=$(remote_main)
        if [[ "$remote" != "$base" ]]; then
          skip_edition "$base" "$remote"
          exit 0
        fi
        ;;
    esac
    exit "$push_status"
  fi
fi

remote=$(remote_main)
if [[ "$remote" != "$edition" ]]; then
  skip_edition "$edition" "$remote"
  exit 0
fi

printf 'edition_sha=%s\n' "$edition" >> "$GITHUB_OUTPUT"

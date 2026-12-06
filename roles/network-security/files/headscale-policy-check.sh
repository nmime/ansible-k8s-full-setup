#!/usr/bin/env bash
# Validate a Headscale policy against the running server, including access
# tests for every source that has an enrolled device. Headscale rejects a
# test whose source or destination resolves to no address, so tests for
# identities without devices are reported and skipped.
# Usage: headscale-policy-check.sh POLICY TESTS GUARD TAG SUBNET EXIT_ENABLED
set -euo pipefail
policy=$1 tests=$2 guard=$3 tag=$4 subnet=$5 exit_enabled=$6

nodes="$(docker exec headscale headscale nodes list -o json)"
active_sources="$(jq -c '[.[] | select((.tags // []) == []) | .user.name + "@"] | unique' <<<"$nodes")"
tag_present="$(jq --arg tag "$tag" 'any(.[]; (.tags // []) | index($tag))' <<<"$nodes")"

runnable="$(
  jq -c --argjson active "$active_sources" --argjson tag_present "$tag_present" --arg tag "$tag" '
    [.[]
     | select(.src as $src | $active | index($src))
     | if $tag_present then . else
         (.accept, .deny) |= (if . == null then null
                              else map(select(startswith($tag + ":") | not)) end)
       end
     | select(((.accept // []) + (.deny // [])) | length > 0)
     | with_entries(select(.value != null))]' "$tests"
)"
skipped="$(jq -r --argjson active "$active_sources" \
  '[.[].src | select(. as $src | $active | index($src) | not)] | unique | join(" ")' "$tests")"
if [ -n "$skipped" ]; then
  echo "Skipped policy tests for sources without enrolled devices: $skipped" >&2
fi
if [ "$tag_present" != true ]; then
  echo "Skipped $tag destinations: no enrolled node carries the tag yet" >&2
fi

# Guard first: a rejected policy must never reach the server, not even empty.
guarded="$(jq -e --arg tag "$tag" --arg subnet "$subnet" --argjson exit_enabled "$exit_enabled" \
  --argjson tests "$runnable" -f "$guard" "$policy")"
printf '%s\n' "$guarded" | docker exec -i headscale headscale policy check --file /dev/stdin
echo "Policy tests run: $(jq length <<<"$runnable")"

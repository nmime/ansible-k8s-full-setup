# Guard the Headscale router trust model, then attach access tests.
# jq -e --arg tag TAG --arg subnet CIDR --argjson exit_enabled BOOL \
#   --argjson tests '[...]' -f headscale-policy-guard.jq policy.hujson
if .tagOwners[$tag] != [] then
  error("tagOwners[\($tag)] must be empty: only server-issued tagged keys may carry the router tag")
elif (.autoApprovers.routes // {}) != {($subnet): [$tag]} then
  error("Only \($tag) may auto-approve exactly the private route \($subnet)")
elif $exit_enabled and .autoApprovers.exitNode != [$tag] then
  error("Exit-node mode is enabled, so only \($tag) may auto-approve exit routes")
elif ($exit_enabled | not) and ((.autoApprovers // {}) | has("exitNode")) then
  error("Exit-node mode is disabled, so no exit-route auto-approval may remain")
else
  .tests = ((.tests // []) + $tests)
end

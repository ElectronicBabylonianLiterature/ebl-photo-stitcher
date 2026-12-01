set -euo pipefail
tag="macos-build-$GITHUB_SHA"
expected='["dependencies-arm64.txt","dependencies-x86_64.txt","eBL_Photo_Stitcher_macOS_arm64.zip","eBL_Photo_Stitcher_macOS_arm64.zip.sha256","eBL_Photo_Stitcher_macOS_x86_64.zip","eBL_Photo_Stitcher_macOS_x86_64.zip.sha256"]'

title="macOS build #$GITHUB_RUN_NUMBER ($(echo "$GITHUB_SHA" | cut -c1-12))"
notes="Build sequence: $GITHUB_RUN_NUMBER

Automated main-branch snapshot of commit $GITHUB_SHA. Select arm64 for Apple Silicon or x86_64 for Intel. These archives are not Developer ID signed/notarized. Build: $GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"

release_json() {
  gh release view "$tag" --json isDraft,isPrerelease,targetCommitish,assets
}
complete() {
  jq -e --argjson expected "$expected" '
    ([.assets[] | select(.state == "uploaded" and .size > 0) | .name] | sort)
    == ($expected | sort)
  ' >/dev/null
}

if release="$(release_json)"; then
  # Only recover our own commit-specific pre-release.
  jq -e --arg sha "$GITHUB_SHA" '
    .isPrerelease and .targetCommitish == $sha
  ' <<< "$release" >/dev/null
  if jq -e '.isDraft == false' <<< "$release" >/dev/null; then
    complete <<< "$release"
    # Never replace assets on an already published snapshot.
    gh api "repos/$GH_REPO/git/ref/tags/$tag" \
      --jq '.object.sha' | grep -Fx "$GITHUB_SHA"
    exit 0
  fi
else
  # Create an unpublished draft first. An interrupted asset upload
  # can be retried without exposing an incomplete download.
  gh release create "$tag" --draft --target "$GITHUB_SHA" \
    --prerelease --latest=false \
    --title "$title" --notes "$notes"
fi

gh release upload "$tag" packages/*.zip packages/*.sha256 packages/dependencies-*.txt --clobber
release_json | complete
gh release edit "$tag" --draft=false --prerelease --latest=false --title "$title" --notes "$notes"

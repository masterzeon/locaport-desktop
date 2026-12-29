#!/usr/bin/env bash
# Start from the event checkout. Only a manual rebuild from main may
# select a different commit, and that tag must still match validation.
set -euo pipefail
revision=$(git rev-parse HEAD)
if [[ -n "$RELEASE_TAG" ]]; then
    [[ $RELEASE_TAG =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 1
    tagged=$(git rev-parse --verify "refs/tags/$RELEASE_TAG^{commit}")
    if [[ "$GITHUB_EVENT_NAME" == workflow_dispatch && "$GITHUB_REF" == refs/heads/main ]]; then
        revision=$tagged
    else
        [[ "$GITHUB_REF" == "refs/tags/$RELEASE_TAG" && "$revision" == "$tagged" ]] || exit 1
    fi
    git merge-base --is-ancestor "$revision" origin/main || {
        echo "Release commit is not on main"
        exit 1
    }
fi
[[ "$revision" == "$VALIDATED_SHA" ]] || {
    echo "Source changed after validation"
    exit 1
}
git checkout --detach "$revision"

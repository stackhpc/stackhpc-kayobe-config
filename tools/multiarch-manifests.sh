#!/usr/bin/env bash
# Script used by the Image build workflow to build & push multiarch manifests.

set -o errexit
set -o xtrace
set -o pipefail

mkdir -p logs

# Run a command, retrying with exponential backoff if it fails. Pulp can return
# a 500 error when a manifest push takes longer than its immediate task timeout.
retry() {
  local attempts=5
  local delay=10
  local attempt
  for ((attempt = 1; attempt <= attempts; attempt++)); do
    if "$@"; then
      return 0
    fi
    if ((attempt < attempts)); then
      echo "Attempt $attempt of $attempts failed, retrying in ${delay}s: $*"
      sleep "$delay"
      delay=$((delay * 2))
    fi
  done
  echo "Failed after $attempts attempts: $*"
  return 1
}

images=$(cat all-pushed-images.txt | sort | uniq)

# Filter out Ubuntu and Rocky Bifrost images
manifest_images=$(echo "$images" \
  | sed -nE 's/-(amd64|aarch64)$//p' \
  | sort | uniq)

if [ -z "$manifest_images" ]; then
  echo "No Rocky overcloud images found. Skipping manifest creation." | tee -a logs/manifest-creation.log
  exit 0
fi

for base_image in $manifest_images; do
  arch_images=""
  for arch in amd64 aarch64; do
    arch_image="${base_image}-${arch}"
    # Check if the image exists in the registry
    if docker manifest inspect "$arch_image" > /dev/null 2>&1; then
      arch_images="$arch_images $arch_image"
    fi
  done
  if [ -n "$arch_images" ]; then
    echo "Creating manifest for $base_image with images:$arch_images" | tee -a logs/manifest-creation.log
    # --amend allows a partially created local manifest list to be retried.
    retry docker manifest create --amend "$base_image" $arch_images | tee -a logs/manifest-creation.log
    retry docker manifest push "$base_image" | tee -a logs/manifest-creation.log
  else
    echo "No images found for $base_image, skipping." | tee -a logs/manifest-creation.log
  fi
done

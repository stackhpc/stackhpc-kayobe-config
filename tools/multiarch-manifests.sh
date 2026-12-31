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
  # Use the images that were pushed. Creating the manifest fails if any of them
  # are missing from the registry.
  arch_images=$(echo "$images" | grep -xF -e "${base_image}-amd64" -e "${base_image}-aarch64" | xargs)
  echo "Creating manifest for $base_image with images: $arch_images" | tee -a logs/manifest-creation.log
  retry docker buildx imagetools create -t "$base_image" $arch_images | tee -a logs/manifest-creation.log
done

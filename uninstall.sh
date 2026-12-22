#!/bin/bash
cd "$(dirname "$0")"

CACHE_DIR=$(find "$HOME/Library/Caches" -maxdepth 3 -type d -name "localization" -ipath "*sagrada*" 2>/dev/null | head -n 1)
if [ -n "$CACHE_DIR" ]; then
    echo "Found cache directory: $CACHE_DIR"
    python3 patch_sagrada.py uninstall --cache-dir "$CACHE_DIR" "$@"
else
    python3 patch_sagrada.py uninstall "$@"
fi

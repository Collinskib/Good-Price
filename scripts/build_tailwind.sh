#!/bin/bash
# Build Tailwind CSS
# This script compiles the Tailwind CSS from source to the static directory

cd "$(dirname "$0")/.."

# Check if tailwindcss binary exists
if [ ! -f ./tailwindcss ]; then
    echo "Error: tailwindcss binary not found. Please install it."
    echo "Download from: https://github.com/tailwindlabs/tailwindcss/releases"
    exit 1
fi

# Check if config file exists
if [ ! -f ./tailwind.config.js ]; then
    echo "Error: tailwind.config.js not found."
    exit 1
fi

# Check if input file exists
if [ ! -f ./static/src/input.css ]; then
    echo "Error: static/src/input.css not found."
    exit 1
fi

# Create dist directory if it doesn't exist
mkdir -p static/dist

# Minify for production
./tailwindcss -i ./static/src/input.css -o ./static/dist/styles.min.css --minify --config ./tailwind.config.js

# Also create a development version (not minified)
./tailwindcss -i ./static/src/input.css -o ./static/dist/styles.css --config ./tailwind.config.js

echo "Tailwind CSS build complete!"
echo "  - Production: static/dist/styles.min.css"
echo "  - Development: static/dist/styles.css"

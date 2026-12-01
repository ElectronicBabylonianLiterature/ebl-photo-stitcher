#!/bin/bash
set -e

echo "Building eBL Photo Stitcher for macOS..."
echo "--------------------------------------"

echo "Installing required packages..."
python3 -m pip install --only-binary=:all: -r requirements.txt -c constraints-macos.txt
python3 -m pip install pyinstaller==6.22.3
python3 -m pip check

echo ""
echo "Building executable with PyInstaller..."
export DYLD_FALLBACK_LIBRARY_PATH="$(brew --prefix cairo)/lib:$(brew --prefix exiv2)/lib:$(brew --prefix inih)/lib"
python3 -c 'import cairosvg, pyexiv2, rawpy, cv2, onnxruntime; from rembg import remove'
python3 -m PyInstaller eBL_Photo_Stitcher_MacOS.spec --clean

echo ""
echo "Build completed successfully!"
echo "Application bundle is located in the dist folder."

#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
swiftc -O -framework Vision -framework CoreGraphics -framework ImageIO -o tools/ocr-vision tools/ocr_vision.swift

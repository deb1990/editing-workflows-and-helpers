#!/bin/zsh
# Symlink shakecut into ~/.local/bin
set -e
DIR=${0:A:h}
mkdir -p ~/.local/bin
chmod +x "$DIR/shakecut"
ln -sf "$DIR/shakecut" ~/.local/bin/shakecut
echo "Installed: ~/.local/bin/shakecut -> $DIR/shakecut"
[[ :$PATH: == *:$HOME/.local/bin:* ]] || echo "Note: add ~/.local/bin to your PATH"

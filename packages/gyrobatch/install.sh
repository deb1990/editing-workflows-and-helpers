#!/bin/zsh
# Symlink gyrobatch into ~/.local/bin
set -e
DIR=${0:A:h}
mkdir -p ~/.local/bin
chmod +x "$DIR/gyrobatch"
ln -sf "$DIR/gyrobatch" ~/.local/bin/gyrobatch
echo "Installed: ~/.local/bin/gyrobatch -> $DIR/gyrobatch"
[[ :$PATH: == *:$HOME/.local/bin:* ]] || echo "Note: add ~/.local/bin to your PATH"

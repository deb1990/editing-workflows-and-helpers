#!/bin/zsh
# Symlink landscapefix into ~/.local/bin
set -e
DIR=${0:A:h}
mkdir -p ~/.local/bin
chmod +x "$DIR/landscapefix"
ln -sf "$DIR/landscapefix" ~/.local/bin/landscapefix
echo "Installed: ~/.local/bin/landscapefix -> $DIR/landscapefix"
[[ :$PATH: == *:$HOME/.local/bin:* ]] || echo "Note: add ~/.local/bin to your PATH"

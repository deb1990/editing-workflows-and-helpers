#!/bin/zsh
# Symlink iphonelut into ~/.local/bin
set -e
DIR=${0:A:h}
mkdir -p ~/.local/bin
chmod +x "$DIR/iphonelut"
ln -sf "$DIR/iphonelut" ~/.local/bin/iphonelut
echo "Installed: ~/.local/bin/iphonelut -> $DIR/iphonelut"
[[ :$PATH: == *:$HOME/.local/bin:* ]] || echo "Note: add ~/.local/bin to your PATH"

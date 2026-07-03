#!/bin/bash

# Напиши свои команды ниже:
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
source $HOME/.cargo/env
cargo install yazi-fm yazi-cli

"""Entry point that PyInstaller packs into BmoB.exe."""
import sys

from brave_multi.launcher import main

main(sys.argv[1:])

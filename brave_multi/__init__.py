"""Brave Multi-Optimized Browser (BmoB): an all-in-one manager for many accounts on Brave."""
import os
import sys

# The folder that holds app/ and workspace/: next to BmoB.exe in the packaged version, else the source folder.
BASE = os.path.dirname(sys.executable if getattr(sys, "frozen", False)
                       else os.path.dirname(os.path.abspath(__file__)))

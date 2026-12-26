"""Starts the comparison: `python tools/compare_models`."""

import pathlib
import sys

# Python only looks inside this folder, and not for the folder itself.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from compare_models import command

sys.exit(command.main())

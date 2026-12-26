"""Starts a program as `python` does, but its bot finds a small Discord.

Usage: launcher.py FILE, or launcher.py -m MODULE. `programs.running`
sets the environment.
"""

import os
import runpy
import sys

from phobos import gateway
from phobos import restful

for client, name in (
    (gateway.GatewayClient, "FAKE_GATEWAY"),
    (restful.RESTClient, "FAKE_REST"),
):
    client.__init__.__kwdefaults__["url"] = os.environ[name]
if sys.argv[1] == "-m":
    runpy.run_module(sys.argv[2], run_name="__main__", alter_sys=True)
else:
    runpy.run_path(sys.argv[1], run_name="__main__")

# PI_TarmacSync.py - TarmacSync loader for XPPython3.
#
# This file never changes. All TarmacSync code lives in the TarmacSync/
# folder, which the SkunkCrafts Updater keeps up to date
# (TarmacSync/skunkcrafts_updater_config.txt).
#
# Normal install: the TarmacSync folder sits next to this file, in
# PythonPlugins. If you moved it to  Resources/plugins/TarmacSync , that
# location is used instead.
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
_plugins = os.path.dirname(_here)
if (not os.path.isfile(os.path.join(_here, "TarmacSync", "main.py"))
        and os.path.isfile(os.path.join(_plugins, "TarmacSync", "main.py"))
        and _plugins not in sys.path):
    sys.path.append(_plugins)

from TarmacSync.main import PythonInterface  # noqa: F401,E402

#!/bin/sh
# Keep RaspyJack in ZeroDesk's virtual framebuffer when launched from the
# browser Apps window. The package launcher uses sudo, which drops LD_PRELOAD.
CINDER_INSTALLED=1 PYTHONPATH=/opt/cinder /usr/bin/python3 - <<'PY' || true
from cinder.hardware import zerodesk
zerodesk.ensure_raspyjack_vfb()
PY

#!/system/bin/sh
# Dedicated volatile optional Java eligibility signal; never a native startup gate.
# This project-owned property is not persisted and carries no exposure/gain value.
# on: exact1; off: delete, falling back to0 while reporting incomplete deletion.
set -eu
PROP=vendor.camera.x17.manual_active
[ "$(id -u)" = 0 ] || { echo 'Root required for optional stock-video signal' >&2; exit 1; }
[ "$#" = 1 ] || { echo 'Expected on, off or status' >&2; exit 2; }
present() { getprop | grep -Fq "[$PROP]: ["; }
case "$1" in
 on)
  if resetprop -n "$PROP" 1 && [ "$(getprop "$PROP")" = 1 ]; then
   echo 'Optional manual eligibility signal active'; exit 0
  fi
  # Never leave a failed activation enabled; native startup is a separate caller.
  resetprop --delete "$PROP" >/dev/null 2>&1 || resetprop -n "$PROP" 0 >/dev/null 2>&1 || true
  echo 'Optional manual eligibility signal was not enabled' >&2; exit 1
  ;;
 off)
  present || { echo 'Optional signal absent'; exit 0; }
  if resetprop --delete "$PROP" && ! present; then
   echo 'Optional signal removed'; exit 0
  fi
  if resetprop -n "$PROP" 0 && [ "$(getprop "$PROP")" = 0 ]; then
   echo 'Optional hook inactive; property deletion incomplete' >&2; exit 1
  fi
  echo 'Optional hook signal could not be cleared; cleanup not verified' >&2; exit 1
  ;;
 status)
  VALUE=$(getprop "$PROP")
  case "$VALUE" in 1) echo active ;; '') echo absent ;; 0) echo inactive ;; *) echo 'inactive-invalid-value' ;; esac
  ;;
 *) echo 'Expected on, off or status' >&2; exit 2 ;;
esac

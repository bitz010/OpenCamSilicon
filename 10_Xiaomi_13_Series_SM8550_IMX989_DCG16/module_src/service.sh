#!/system/bin/sh
MODDIR=${0%/*}
i=0
while [ "$(getprop sys.boot_completed)" != "1" ] && [ "$i" -lt 60 ]; do
  sleep 1
  i=$((i + 1))
done
sleep 2
if [ -f "$MODDIR/.state" ]; then
  ST=$(cat "$MODDIR/.state" 2>/dev/null)
  case "$ST" in
    full:50*|on:50*)    sh "$MODDIR/dcg.sh" on 50 1 ;;
    full:30pda*)        sh "$MODDIR/dcg.sh" on 30pda 1 ;;
    full:30pdb*)        sh "$MODDIR/dcg.sh" on 30pdb 1 ;;
    full:30*|on:30*)    sh "$MODDIR/dcg.sh" on 30 1 ;;
  esac
fi

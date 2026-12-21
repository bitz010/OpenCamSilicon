#!/system/bin/sh
ui_print "============================================================"
ui_print " IMX989 DCG16 50fps Hot-Toggle v1.8 (PDAF 0x3087 A/B Test)  "
ui_print "============================================================"

chmod 0755 "$MODPATH/dcg.sh" "$MODPATH/action.sh" "$MODPATH/service.sh"
chmod 0644 "$MODPATH/payload/"*/* 2>/dev/null || true

ui_print "- Installed OK (zero device prop check; auto ABI detection)."
ui_print "- Bundled payloads: nuwa_hyperos / ishtar_hyperos / ishtar_miui14"
ui_print "- v1.8: keep v1.7 stable default + add AF A/B tests (30pda / 30pdb)"

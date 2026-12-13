ui_print "***********************************************"
ui_print "* OnePlus Pad 3 Pro Simulated DCG RAW HAL     *"
ui_print "* Virtual Camera ID 9 Deployment              *"
ui_print "***********************************************"

ui_print "- Target: Snapdragon 8 Elite (SM8850P), OPD2513"
ui_print "- Sensor: SmartSens SC1320CS (icelandmain)"
ui_print "- Output: 16-bit Linear RAW_SENSOR (4160x3120)"
ui_print "- Setting up HAL provider shim..."

set_perm "$MODPATH/system/vendor/lib64/camx.provider-impl.so" 0 0 0644 "u:object_r:vendor_file:s0"
set_perm "$MODPATH/post-fs-data.sh" 0 0 0755
set_perm "$MODPATH/service.sh" 0 0 0755

ui_print "- Installation complete! Reboot to activate Camera 9."

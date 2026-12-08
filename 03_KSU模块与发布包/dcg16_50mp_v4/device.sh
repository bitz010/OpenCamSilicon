#!/system/bin/sh

supported_device() {
  [ "$(getprop ro.product.model)" = V2242A ] &&
  [ "$(getprop ro.vendor.build.fingerprint)" = 'vivo/PD2242/PD2242:13/TP1A.220624.014/compiler260820190357:user/release-keys' ] &&
  [ "$(uname -r)" = '5.15.197-@Coolpak@Kugouzei_NB_LKM' ]
}

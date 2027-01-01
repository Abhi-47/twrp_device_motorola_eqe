#!/system/bin/sh
LOG=/tmp/eqe_touch.log
echo "=== eqe_touch_usb start ===" >> "$LOG"
uname -a >> "$LOG" 2>&1
if [ ! -f /vendor_dlkm/lib/modules/goodix_brl_mmi.ko ]; then
    mount /vendor_dlkm >> "$LOG" 2>&1 || true
fi
for m in panel_event_notifier.ko mmi_annotate.ko mmi_info.ko mmi_relay.ko sensors_class.ko touchscreen_mmi.ko goodix_brl_mmi.ko goodix_fod_mmi.ko; do
    base="${m%.ko}"
    if ! grep -qE "^${base} " /proc/modules 2>/dev/null; then
        if [ -f "/vendor_dlkm/lib/modules/$m" ]; then
            insmod "/vendor_dlkm/lib/modules/$m" >> "$LOG" 2>&1
            echo "insmod $m rc=$?" >> "$LOG"
        fi
    else
        echo "already loaded: $m" >> "$LOG"
    fi
done
UDC="$(ls /sys/class/udc 2>/dev/null | head -n1)"
echo "UDC=$UDC ffs.ready=$(getprop sys.usb.ffs.ready) config=$(getprop sys.usb.config) state=$(getprop sys.usb.state)" >> "$LOG"
if [ -n "$UDC" ]; then
    setprop sys.usb.controller "$UDC"
    echo peripheral > /sys/bus/platform/devices/a600000.ssusb/mode 2>/dev/null || true
    if [ "$(cat /config/usb_gadget/g1/UDC 2>/dev/null)" != "$UDC" ]; then
        setprop sys.usb.config adb
        start adbd
        sleep 2
        if [ "$(getprop sys.usb.ffs.ready)" = "1" ]; then
            echo 0x18d1 > /config/usb_gadget/g1/idVendor 2>/dev/null || true
            echo 0xd001 > /config/usb_gadget/g1/idProduct 2>/dev/null || true
            mkdir -p /config/usb_gadget/g1/configs/b.1/strings/0x409 2>/dev/null || true
            echo adb > /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration 2>/dev/null || true
            ln -sf /config/usb_gadget/g1/functions/ffs.adb /config/usb_gadget/g1/configs/b.1/f1 2>/dev/null || true
            echo "$UDC" > /config/usb_gadget/g1/UDC 2>/dev/null || true
            setprop sys.usb.state adb
        fi
    fi
fi
echo "after UDC=$(cat /config/usb_gadget/g1/UDC 2>/dev/null) state=$(getprop sys.usb.state)" >> "$LOG"
exit 0

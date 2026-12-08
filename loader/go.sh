#!/bin/sh
# Run on the router as:  sh /var/go.sh &
# Stops network DMA (so nothing writes into RAM after Linux is gone),
# then boots NetBSD with spkboot.ko.  The telnet session drops when the
# interfaces go down; HUP is ignored so this script carries on.
# The stock BusyBox has no sleep and no $((...)), so delays are loops.
trap '' HUP
for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do :; done
for i in br0 wlan0 eth0 eth1 eth2 eth3; do
	ifconfig $i down 2>/dev/null
done
for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do :; done
insmod /var/spkboot.ko

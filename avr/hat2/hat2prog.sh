stty -F /dev/ttyUSB0 19200
echo > /dev/ttyUSB0
echo "reboot" > /dev/ttyUSB0
sleep 1
avrdude -p m128 -c avr109 -P /dev/ttyUSB0 -b 19200 -U flash:w:$1 -u

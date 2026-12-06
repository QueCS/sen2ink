# Sen2Ink

Capture Sensirion Sen66 sensor data in InfluxDB V2 and render it on a Pimoroni Inky Impression e-ink display.

## Configuration of the RPi

Activate I2C and SPI support: `sudo raspi-config`
Free the Chip Select GPIO8 pin: `echo "dtoverlay=spi0-0cs" | sudo tee -a /boot/firmware/config.txt`
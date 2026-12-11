# Sen2Ink

Capture Sensirion Sen66 sensor data in InfluxDB 3 Core and render a plot of the evolution of air quality metrics over the last 24h (by default) on a Pimoroni Inky Impression 7.3" e-ink display.

## Configuration
### Hardware
#### 1. Activate I2C and SPI support
    sudo raspi-config

#### 2. Free the Chip Select GPIO8 pin
    echo "dtoverlay=spi0-0cs" | sudo tee -a /boot/firmware/config.txt

### InfluxDB 3 Core
#### 1. Install the engine following the [official documentation](https://docs.influxdata.com/influxdb3/core/install/#install)
    curl -O https://www.influxdata.com/d/install_influxdb3.sh && sh install_influxdb3.sh 

#### 2. Enable its systemd unit and launch it
    sudo systemctl enable --now influxdb3-core

#### 3. Create an admin token and save it somewhere safe
    influxdb3 create token --admin

#### 4. Create a new database that will store Sen2Ink sensor data
    influxdb3 create database sen2ink --token your_admin_token

#### 5. Create a R/W token for this new database and save it somewhere safe
    influxdb3 create token --database sen2ink --read-write --token your_admin_token

### Sen2Ink
#### 1. Clone and move in the repository
    git clone https://github.com/QueCS/sen2ink.git && cd sen2ink

#### 2. Install the project dependencies using uv (or any other python project manager)
    uv sync

#### 3. Adjust `config.toml` according to your setup
    nano config.toml

## Deploy Sen2Ink
#### 1. Copy the provided systemctl service unit file to the proper directory
    sudo cp deploy/sen2ink.service /etc/systemd/system

#### 2. Adjust `User`, `WorkingDirectory` and `ExecStart` according to your setup
    sudo nano /etc/systemd/system/sen2ink.service
#### 3. Reload systemd
    sudo systemctl daemon-reload

#### 4. Enable the unit and launch it
    sudo systemctl enable --now sen2ink.service
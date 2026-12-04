# GPIO logic monitor

**Tools → GPIO → Logic monitor** draws a live, read-only trace of one GPIO
line. It is useful for buttons, relays, sensors and checking whether a bus is
idle.

![GPIO logic monitor](screenshots/31-gpio-logic.png)

## Run it

1. Open **Tools → GPIO**.
2. Choose **Logic monitor**.
3. Enter a chip and line, for example `gpiochip0 17`.
4. The monitor starts polling. Press `S` to stop or start again, `R` to reset
   the trace.

The screen shows the current level, transitions, estimated frequency, duty
cycle, sample count and elapsed time.

## What it is not

This is a **slow logic monitor**, not a logic analyzer. It runs `gpioget` in a
userspace loop at roughly 30 Hz, so it will miss fast edges and cannot decode
a 115200-baud UART or a high-speed SPI bus. It is honest about that on screen.

A future release could add a kernel-edge or C helper capture path for faster
protocol decoding. This build does not pretend to have one.

## I2C inventory

**GPIO → I2C devices** scans bus 1 and labels common addresses:

| Address | Common device |
|---|---|
| `0x3c` | SSD1306 OLED |
| `0x43` | PI4IOE5V6408 expander |
| `0x68` | RX8130 RTC / MPU-6050 |
| `0x76` | BME280 / BME680 |
| `0x48` | ADS1115 ADC |
| `0x50` | EEPROM |

`UU` means the address is in use by a kernel driver.

## Safety

The monitor is read-only. Cinder does **not** expose `gpioset`: the
CardputerZero GPIO lines overlap the display, keyboard, audio codec and power
rails, and a wrong write can blank the panel or brown out the board.

If you need to drive a pin, use a separate, reviewed helper with a known board
map and your own risk assessment. Do not add a generic write button to this
screen.

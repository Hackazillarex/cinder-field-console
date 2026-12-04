# Logic monitor

**Tools → Logic** draws a live, read-only trace of a GPIO pin. It is useful
for buttons, relays, sensors and checking whether a bus is idle.

You do **not** need to know a chip name or line number. Logic opens in
**Auto** mode and picks a pin for you.

## Run it

Open **Tools → Logic**. It starts in **Auto** mode:

1. Cinder watches the readable input pins for a moment.
2. It traces the pin with the most activity.
3. If nothing is connected or no pin changes, it shows a clearly labelled
   **DEMO** trace instead of a blank screen.

There is no chip/line prompt and no required selection.

You can override Auto when you want to:

| Key | Action |
|---|---|
| `S` | Start / stop the live trace |
| `R` | Reset the trace |
| `P` | Pick a specific pin |
| `A` | Run Auto again after connecting a signal |
| `D` | Switch to the demo trace |
| `?` | Help |
| `Esc` | Back |

**Tools → GPIO → Pin monitor** opens the same pin picker if you want to choose
a line manually. Most people never need it.

![Pin picker](screenshots/32-pin-picker.png)

![GPIO logic monitor](screenshots/31-gpio-logic.png)

## When a pin fails

Cinder reads a pin once before starting. If that fails, the screen shows the
actual error and common causes:

- the line is already used by a kernel driver
- the line is output-only
- permission was denied
- the chip or line disappeared

Press `P` to choose another pin, `A` to re-run Auto, or `D` for the demo. No
trace is shown for a pin that could not be opened.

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

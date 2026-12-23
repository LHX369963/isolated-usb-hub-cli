# isolated-usb-hub-cli

Concise CLI (`hubctl`) for the 6-port isolated programmable USB hub ([firmware & hardware](https://github.com/LHX369963/isolated-usb-hub)).

## Install

```bash
pip install -e .
```

## Usage

Auto-detects the hub CDC ACM device (`0483:5740`). Override with `-p /dev/...` or `HUBCTL_PORT`.

```bash
hubctl                 # read current state (alias for: hubctl status)
hubctl ports           # list detected hub CDC ports
hubctl on 1            # enable port 1
hubctl off 2 3         # disable ports 2 and 3
hubctl toggle 4        # toggle port 4
hubctl cycle 5         # power-cycle port 5 (default 1.0 s off)
hubctl cycle 5 -w 0.5  # power-cycle port 5 with 0.5 s off time
hubctl set 0x3f        # set 6-bit mask directly
hubctl all on          # enable all 6 ports
hubctl all off         # disable all 6 ports
hubctl reboot          # reboot hub MCU
hubctl --json status   # machine-readable JSON output
```

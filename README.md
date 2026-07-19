# SNACK-O-MATIC 3000 🥤

An interactive vending machine simulation built in pure Python with Tkinter — no
external dependencies, no installs. A single script, a real GUI window, cash and
card payment, animated dispensing, change calculation, and sound.

![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

## Run it

```bash
python vending_machine.py
```

That's it. It uses only the Python standard library. Sound effects work on
Windows (via `winsound`); everything else runs identically, just silent.

## Features

- **9 stocked products** on a 3×3 grid with codes, prices, live stock counts and
  `SOLD OUT` states.
- **Two ways to pick:** click a product card, or punch its 2-digit code on the
  keypad (physical number keys, Enter and Backspace work too).
- **Cash payment:** insert denominations (₹5–₹500), credit accumulates, it
  auto-vends once the price is covered and returns change broken down into real
  notes and coins.
- **Card payment:** a full card terminal — tap / insert / swipe → 4-digit PIN pad
  → processing animation → approve and dispense. Wrong PIN is rejected; the card
  blocks after 3 failed attempts.
- **Animated dispense** into the collection tray with an LCD status screen that
  narrates every step.
- **Refund** returns any inserted cash.
- **Admin panel** (⚙) shows session takings and items sold, and restocks the
  machine.

## Controls

| Action | How |
| --- | --- |
| Select an item | Click its card, or type its code (e.g. `11`) + `OK` |
| Insert cash | Tap a denomination button |
| Pay by card | Select an item first, then **PAY BY CARD** |
| Refund inserted cash | **↺ REFUND** |
| Restock / view sales | **⚙ ADMIN** (restock code: `1234`) |

## Configuration

A few constants at the top of `vending_machine.py` control behaviour:

```python
CARD_PIN = "1234"        # the card PIN the terminal checks against (4 digits)
MAX_PIN_ATTEMPTS = 3     # wrong tries before the card is blocked
CURRENCY = "₹"           # currency symbol shown throughout
DENOMS   = [500, 200, 100, 50, 20, 10, 5]  # notes/coins for insert + change
SOUND_ON = True          # toggle beep sound effects (Windows only)
```

Products, prices and starting stock are defined in `build_products()`.

## Note

The card PIN lives in the source purely because this is a simulation. Real card
systems verify the PIN on the chip / by the bank and never store it in
plaintext — don't reuse this pattern anywhere that touches real money.

# Alarm clock: button controls

The clock has two alarms. Each has a time and a day choice: `1-5` workdays, `6-7` weekend, `1-7` every day, `OncE` once. A `OncE` alarm rings at the next occurrence of its time and then turns itself off; snooze works as usual. The time comes from the internet; until the first sync the clock does not ring.

## What the display and indicators show

| Display | Meaning |
|---|---|
| time, colon blinks once per second | time is OK |
| time, colon blinks twice per second | time has not been synced for over 24 hours |
| `----` | time is not known yet |
| ` 1°C`, `-12°` | outdoor temperature, the BAT indicator is lit meanwhile |
| `--°C` | outdoor temperature is not known |

| ALARM 1 / ALARM 2 indicator | Meaning |
|---|---|
| off | alarm disabled |
| on | alarm enabled |
| slow blink | alarm is in snooze |
| fast blink | alarm is ringing, being set, or the display is showing its time |

Display and indicator brightness follow the ambient light: dim in the dark, full otherwise. While ringing they are always at full brightness.

## Normal operation

| Button | Short press | Hold (1 s) |
|---|---|---|
| ALARM 1 | turns alarm 1 on or off, when turned on shows its time for 3 s | set alarm 1 |
| ALARM 2 | turns alarm 2 on or off, when turned on shows its time for 3 s | set alarm 2 |
| MEM/SET | shows the next alarm for 3 s with its indicator blinking, `----` if none | shows how many hours and minutes ago the time was last synced |
| RADIO | test playback and volume setting | |
| SNOOZE (bar) | shows the outdoor temperature for 5 s, another press returns to the time | |
| BACKWARD (−) | closes the blinds | moves the blinds down |
| FORWARD (+) | opens the blinds | moves the blinds up |

## Setting an alarm

1. Hold **ALARM 1** or **ALARM 2**. The display shows the alarm time and its indicator blinks fast.
2. **BACKWARD** adds hours, **FORWARD** minutes. When held, the value keeps changing and speeds up after a while. Hour 23 is followed by 0, minute 59 by 0.
3. Press **ALARM** again. The display shows the day choice.
4. **BACKWARD** and **FORWARD** cycle through `1-5`, `6-7`, `1-7` and `OncE`.
5. Press **ALARM**. The alarm is saved and enabled.

**RADIO** cancels the setting at any time without saving. With no button press the setting is cancelled after 30 s. If an alarm starts ringing during setting or playback, the setting is cancelled and playback stops.

## Volume

1. Press **RADIO**. The alarm 1 track starts with a smooth fade-in and the display shows the volume in percent. Another **RADIO** press switches to the alarm 2 track, a third one stops playback.
2. **ALARM 1** lowers the volume, **ALARM 2** raises it, in 10 % steps. The minimum is 10 %.
3. Without presses it plays track 1, then track 2, and then stops by itself.

The volume is shared by both alarms and is saved.

## When the alarm rings

Ringing starts quietly and gets louder over 10 s. While ringing and in snooze the display alternates 5 s of time and 2 s of outdoor temperature.

| Button | What it does |
|---|---|
| **SNOOZE (bar)** | silences the alarm, it rings again in 5 minutes |
| **ALARM 1** or **ALARM 2** | stops the alarm until next time, works during snooze too |

If ringing is not stopped, it ends by itself once the track has played through. The alarm stays enabled and rings again on the next chosen day.

## Saving

Alarms and volume are kept even after a power outage.

# Safe mode (e.g. brownout or hard fault): the alarm clock must not stay stopped, reset.
# Exception is safe mode requested by the user with the button at start.
import time

import microcontroller
import supervisor

if supervisor.runtime.safe_mode_reason != supervisor.SafeModeReason.USER:
    time.sleep(5)
    microcontroller.reset()

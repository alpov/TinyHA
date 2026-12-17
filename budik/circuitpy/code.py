# Alarm clock: app start after power-up, see ANALYZA.md 5 and 7.1.
# Ctrl-C in the serial console = REPL, then experiments via  import tools.menu
# Any other error = print and reset, so the alarm clock does not stay stopped.
import time
import traceback

import microcontroller
import supervisor

RESET_DELAY_S = 5

# Uploading MP3 or config from the PC must not restart the clock and lose the time
supervisor.runtime.autoreload = False

try:
    import app

    app.main()
except KeyboardInterrupt:
    print("Alarm clock stopped, REPL. Tests: import tools.menu, restart: Ctrl-D")
except Exception as err:  # noqa: BLE001 - anything else = reset
    traceback.print_exception(err)
    print("Reset in", RESET_DELAY_S, "s")
    time.sleep(RESET_DELAY_S)
    microcontroller.reset()

# Menu of experiments and tests on the board. Started manually from the REPL:
#   Ctrl-C (stops the alarm clock), then  import tools.menu
# A single test without the menu:  import tools.test_light as t; t.main()
# End of a test or Ctrl-C in a test = soft reload, which starts the alarm clock again (code.py).
import sys

import supervisor

TESTS = (
    ("m0", "modules and memory check", "tools.check_m0"),
    ("display", "TM1637 display", "tools.test_display"),
    ("audio", "tone, channels, volume, MP3", "tools.test_audio"),
    ("play", "MP3 in a loop at full volume", "tools.play"),
    ("modules", "display.py and audio.py together", "tools.test_modules"),
    ("buttons", "button calibration", "tools.calibrate"),
    ("clock", "WiFi, NTP and time on the display", "tools.test_clock"),
    ("light", "photoresistor and indicators", "tools.test_light"),
    ("outdoor", "outdoor temperature over HTTP", "tools.test_outdoor"),
    ("alarm", "alarm with shortened times, no NVM", "tools.test_alarm"),
)


def choose():
    print()
    print("== Alarm clock, tests ==")
    for i, (name, note, _) in enumerate(TESTS, 1):
        print(" {}  {:8s} {}".format(i, name, note))
    while True:
        answer = input("Test number or name, empty = quit: ").strip()
        if not answer:
            return None
        for i, test in enumerate(TESTS, 1):
            if answer in (str(i), test[0]):
                return test
        print("Unknown test:", answer)


def run(test):
    name, _, module = test
    print("== Test", name, "== exit with Ctrl-C")
    try:
        __import__(module)
        sys.modules[module].main()
        print("== Test", name, "finished ==")
    except KeyboardInterrupt:
        print("== Test", name, "interrupted ==")
    # Reload frees pins and memory and starts the alarm clock again
    supervisor.reload()


TEST = choose()
if TEST is not None:
    run(TEST)

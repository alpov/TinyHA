# Pin assignment, see ANALYZA.md ch. 3
import board

TM_CLK = board.GP4
TM_DIO = board.GP5

I2S_BCLK = board.GP6
I2S_LRCLK = board.GP7
I2S_DIN = board.GP8

BTN_A = board.GP26
BTN_B = board.GP27
LIGHT = board.GP28

LED1 = board.GP10
LED2 = board.GP11
LED_BAT = board.GP12  # under the BAT icon, lit while outdoor temperature is shown

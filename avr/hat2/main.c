#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <avr/io.h>
#include <avr/interrupt.h>
#include <avr/power.h>
#include <avr/eeprom.h>
#include <avr/wdt.h>
#include <avr/pgmspace.h>
#include <util/delay.h>
#include <util/atomic.h>
#include "hw.h"
#include "scheduler.h"
#include "comm.h"
#include "uart.h"
#include "1wire.h"


#define CMD_BUFFER_LEN 64
#define MAX_OW_ROMS    16

static int uart_putchar(char c, FILE *stream) { uart_putc(c); return 0; }
static FILE mystdout = FDEV_SETUP_STREAM(uart_putchar, NULL, _FDEV_SETUP_WRITE);

static uint16_t out_value = 0x0000;

static uint8_t ow_rom[8][MAX_OW_ROMS];
static uint8_t ow_count = 0;

static uint16_t comm_led_delay;
static uint16_t uptime_sec_delay;

static uint8_t in_mask;
static uint8_t in_old;
static uint8_t in_chg_val;
static uint32_t in_chg_time;


ISR(TIMER1_COMPA_vect)
{
    TickCounter++;
}

static void prepare_iget(char *s)
{
    uint8_t in_new = get_in();
    uint32_t in_diff_time = stats.uptime - in_chg_time;
    if (in_chg_val == 0) in_diff_time = 0;
    sprintf_P(s, PSTR("%.2X %.2X %lu"), in_new, in_chg_val, in_diff_time);
    in_chg_val = 0;
}

static void uart_process_command(char *cmd)
{
    static char s[32];

    //printf_P(PSTR("received: '%s'\n"), cmd);
    stats.cmd_all++;

    char *token;
    token = strtok(cmd, " ");

    if (strcasecmp_P(token, PSTR("VER")) == 0) {
        printf_P(PSTR("OK 1\n"));
    }
    else if (strcasecmp_P(token, PSTR("LED")) == 0) {
        token = strtok(NULL, " ");
        uint16_t led = strtoul(token, NULL, 0);
        token = strtok(NULL, " ");
        uint16_t value = strtoul(token, NULL, 0);
        switch (led) {
            case 0: led_a(value); break;
            case 1: led_b(value); break;
        }
        printf_P(PSTR("OK\n"));
    }
    else if (strcasecmp_P(token, PSTR("REBOOT")) == 0) {
        printf_P(PSTR("OK\n"));
        wdt_enable(WDTO_250MS);
        while (1) {}
    }
    else if (strcasecmp_P(token, PSTR("STATS")) == 0) {
        printf_P(PSTR("OK"));
        for (uint8_t i = 0; i < sizeof(stats)/sizeof(uint32_t); i++) {
            printf_P(PSTR(" %lu"), ((uint32_t*)(&stats))[i]);
        }
        printf_P(PSTR("\n"));
    }
    else if (strcasecmp_P(token, PSTR("IGET")) == 0) {
        prepare_iget(s);
        printf_P(PSTR("OK %s\n"), s);
    }
    else if (strcasecmp_P(token, PSTR("ICONFIG")) == 0) {
        token = strtok(NULL, " ");
        in_mask = strtoul(token, NULL, 16);
        in_old = get_in();
        in_chg_val = 0;
        printf_P(PSTR("OK\n"));
    }
    else if (strcasecmp_P(token, PSTR("OSET")) == 0) {
        token = strtok(NULL, " ");
        uint16_t value = strtoul(token, NULL, 16);
        out_value = value;
        set_outA((out_value >> 0) & 0xFF);
        set_outB((out_value >> 8) & 0xFF);
        printf_P(PSTR("OK\n"));
    }
    else if (strcasecmp_P(token, PSTR("OGET")) == 0) {
        printf_P(PSTR("OK %.4X\n"), out_value);
    }
    else if (strcasecmp_P(token, PSTR("OSETBIT")) == 0) {
        token = strtok(NULL, " ");
        uint16_t value = strtoul(token, NULL, 16);
        out_value |= value;
        set_outA((out_value >> 0) & 0xFF);
        set_outB((out_value >> 8) & 0xFF);
        printf_P(PSTR("OK\n"));
    }
    else if (strcasecmp_P(token, PSTR("OCLRBIT")) == 0) {
        token = strtok(NULL, " ");
        uint16_t value = strtoul(token, NULL, 16);
        out_value &= ~value;
        set_outA((out_value >> 0) & 0xFF);
        set_outB((out_value >> 8) & 0xFF);
        printf_P(PSTR("OK\n"));
    }
    else if (strcasecmp_P(token, PSTR("COMMWR")) == 0) {
        token = strtok(NULL, " ");
        uint16_t addr = strtoul(token, NULL, 0);
        token = strtok(NULL, " ");
        uint16_t cmd = strtoul(token, NULL, 0);
        token = strtok(NULL, " ");
        uint16_t value = strtoul(token, NULL, 0);
        if (comm_send_ex(addr, cmd, value)) {
            printf_P(PSTR("OK\n"));
        } else {
            printf_P(PSTR("ERR\n"));
        }
    }
    else if (strcasecmp_P(token, PSTR("COMMRD")) == 0) {
        token = strtok(NULL, " ");
        uint16_t addr = strtoul(token, NULL, 0);
        token = strtok(NULL, " ");
        uint16_t cmd = strtoul(token, NULL, 0);
        token = strtok(NULL, " ");
        uint16_t value = strtoul(token, NULL, 0);
        uint16_t value2;
        if (comm_recv_ex(addr, cmd, value, &value2)) {
            printf_P(PSTR("OK %d\n"), value2);
        } else {
            printf_P(PSTR("ERR\n"));
        }
    }
    else if (strcasecmp_P(token, PSTR("OWSCAN")) == 0) {
        int8_t result;
        uint8_t rom[8];
        ow_count = 0;
        result = OWFirst(rom);
        if (result == OW_NOPRESENCE) {
            printf_P(PSTR("OK NOPRESENCE"));
        } else if (result == OW_BADWIRE) {
            printf_P(PSTR("OK BADWIRE"));
        } else if (result == OW_BADCRC) {
            printf_P(PSTR("OK BADCRC"));
        } else {
            printf_P(PSTR("OK"));
            while (result == OW_FOUND) {
                printf_P(PSTR(" "));
                for (uint8_t i = 0; i < sizeof(rom); i++) printf_P(PSTR("%.2X"), rom[i]);
                memcpy(ow_rom[ow_count], rom, sizeof(rom));
                ow_count++;
                result = OWNext(rom);
            }
        }
        printf_P(PSTR("\n"));
        token = strtok(NULL, " ");
        uint16_t value = strtoul(token, NULL, 0);
        if (value == 0) {
            // zero or missing parameter => trigger new conversion
            OWConvertAll(false);
        }
    }
    else if (strcasecmp_P(token, PSTR("OWCONV")) == 0) {
        token = strtok(NULL, " ");
        uint16_t value = strtoul(token, NULL, 0);
        OWConvertAll(value ? true : false);
        printf_P(PSTR("OK\n"));
    }
    else if (strcasecmp_P(token, PSTR("OWRD")) == 0) {
        printf_P(PSTR("OK"));
        for (uint8_t i = 0; i < ow_count; i++) {
            int16_t temp;
            if (OWReadTemperature(ow_rom[i], &temp)) {
                printf_P(PSTR(" %d"), temp);
            } else {
                printf_P(PSTR(" X"));
            }
        }
        printf_P(PSTR("\n"));
        token = strtok(NULL, " ");
        uint16_t value = strtoul(token, NULL, 0);
        if (value == 0) {
            // zero or missing parameter => trigger new conversion
            OWConvertAll(false);
        }
    }
    else if (strcasecmp_P(token, PSTR("SEQ1")) == 0) {
        static const uint8_t devs[] PROGMEM = { 1, 2, 3, 6, 7, 8, 9, 10 };
        uint8_t state = 0;
        uint8_t valid = 0;
        for (uint8_t i = 0; i < sizeof(devs); i++) {
            uint16_t ret;
            valid >>= 1;
            state >>= 1;
            valid |= comm_recv_ex(pgm_read_byte(&devs[i]), 50 /*GET_STATE*/, 1 /*NA*/, &ret) ? 0x80 : 0;
            state |= (ret & 0x0001) ? 0 : 0x80;
        }
        prepare_iget(s);
        printf_P(PSTR("OK %.2X %.2X %s %.4X\n"), state, valid, s, out_value);
    }
    else if (strcasecmp_P(token, PSTR("SEQ2")) == 0) {
        uint8_t valid = 0;
        uint8_t idx = 0;
        uint16_t ret;

        valid |= comm_recv_ex(20 /*FLOW-TANK*/, 12 /*GET_LITRES*/, 1 /*NA*/, &ret) ? 0x01 : 0;
        idx += sprintf_P(&s[idx], PSTR(" %u"), ret);
        valid |= comm_recv_ex(20 /*FLOW-TANK*/, 21 /*GET_OCCUP*/, 1 /*NA*/, &ret) ? 0x02 : 0;
        idx += sprintf_P(&s[idx], PSTR(" %u"), ret);

        valid |= comm_recv_ex(22 /*kWh*/, 31 /*GET_PULSES*/, 1 /*NA*/, &ret) ? 0x04 : 0;
        idx += sprintf_P(&s[idx], PSTR(" %lu"), ret * 2UL); // 500 imp/kWh = 2 Wh/imp
        valid |= comm_recv_ex(22 /*kWh*/, 32 /*GET_PPERIOD*/, 1 /*NA*/, &ret) ? 0x08 : 0;
        idx += sprintf_P(&s[idx], PSTR(" %lu"), (ret == 65535) ? 0 : (7200000UL / ret)); // 1 ms per 2 Wh => W

        valid |= comm_recv_ex(30 /*power*/, 11 /*GET_I_U_BATT*/, 1 /*NA*/, &ret) ? 0x10 : 0;
        int8_t meas_i = (ret >> 8) & 0xFF;
        uint8_t meas_u = (ret >> 0) & 0xFF;
        char sign = (meas_i < 0) ? '-' : '+';
        if (meas_i < 0) meas_i = -meas_i;
        idx += sprintf_P(&s[idx], PSTR(" %c%u.%.2u %u.%u"), sign, ((uint16_t)meas_i * 5) / 100, ((uint16_t)meas_i * 5) % 100, meas_u / 10, meas_u % 10);

        valid |= comm_recv_ex(30 /*power*/, 12 /*GET_I_OUT_STATE*/, 1 /*NA*/, &ret) ? 0x20 : 0;
        meas_i = (ret >> 8) & 0xFF;
        sign = (meas_i < 0) ? '-' : '+';
        if (meas_i < 0) meas_i = -meas_i;
        idx += sprintf_P(&s[idx], PSTR(" %c%u.%.2u"), sign, ((uint16_t)meas_i * 5) / 100, ((uint16_t)meas_i * 5) % 100);

        printf_P(PSTR("OK%s %.2X\n"), s, valid);
    }
    else {
        //printf_P(PSTR("ERR\n"));
        stats.cmd_unknown++;
    }
}

static void uart_byte_available(uint8_t c)
{
    static uint16_t cnt;
    static char data[CMD_BUFFER_LEN];

    if (cnt < CMD_BUFFER_LEN && c >= 32 && c <= 126) {
        data[cnt++] = c;
    }

    if ((c == '\n' || c == '\r') && cnt > 0) {
        data[cnt] = '\0';
        led_comm(1);
        ResetDelay(&comm_led_delay);
        uart_process_command(data);
        cnt = 0;
    }
}

int main(void)
{
    clock_prescale_set(clock_div_4);

    // outputs
    DDRA = 0x7F;
    DDRC = _BV(PC4) | _BV(PC5) | _BV(PC6) | _BV(PC7);
    DDRD = _BV(PD4);
    DDRF = 0x7F;
    PORTA = _BV(PA7);
    PORTB = _BV(PB0) | _BV(PB1);
    PORTC = _BV(PC0) | _BV(PC1) | _BV(PC2) | _BV(PC3);
    PORTD = _BV(PD6) | _BV(PD7);
    PORTE = _BV(PE2) | _BV(PE3) | _BV(PE4) | _BV(PE5);
    PORTF = _BV(PF7);
    set_outA(0);
    set_outB(0);

    // flash leds
    led_a(1); led_b(1);
    _delay_ms(200);
    led_a(0); led_b(0);
    _delay_ms(200);
    led_a(1); led_b(1);
    _delay_ms(200);
    led_a(0); led_b(0);
    _delay_ms(200);
    led_a(1); led_b(1);
    _delay_ms(200);
    led_a(0); led_b(0);

    comm_init();
    uart_init((UART_BAUD_SELECT_DOUBLE_SPEED(19200, F_CPU));
    stdout = &mystdout;

    OWInit();

    OCR1A = (uint16_t)(F_CPU/8*0.001)-1;
    TCCR1B |= _BV(CS11) | _BV(WGM12);
    TIMSK |= _BV(OCIE1A);
    sei();

    while (1) {

        // text procotol handling
        uint16_t c = uart_getc();
        while (!(c & UART_NO_DATA)) {
            uart_byte_available(c);
            c = uart_getc();
        }

        do {} while (comm_recv(NULL, NULL));

        if (HasDelayElapsed(50, &comm_led_delay, false)) {
            led_comm(0);
        }

        if (HasDelayElapsed(1000, &uptime_sec_delay, false)) {
            uptime_sec_delay += 1000;
            stats.uptime++;
        }

        uint8_t in_new = get_in();
        uint8_t in_diff = (in_old ^ in_new) & in_mask;
        if (in_diff) {
            in_old = in_new;
            in_chg_val |= in_diff;
            in_chg_time = stats.uptime;
        }

        OWConvertAllPoll();
    }
}

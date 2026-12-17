#include <stdbool.h>
#include <avr/io.h>
#include <avr/interrupt.h>
#include <avr/sleep.h>
#include <avr/eeprom.h>
#include <util/delay.h>
#include "hw.h"
#include "uart.h"
#include "scheduler.h"
#include "comm.h"

commStats_t stats;

static enum { ST_ADDR, ST_CMD, ST_VALUE1, ST_VALUE2, ST_XOR } state = ST_ADDR;


bool comm_send_ex(uint8_t addr, uint8_t cmd, uint16_t value)
{
    uint8_t retry = 10; // max. 50ms cekani na uvolneni sbernice

    while (retry) {
        if (comm_is_ready()) {
            comm_send(addr, cmd, value);
            stats.comm_send_ok++;
            return true;
        } else {
            _delay_ms(5);
            do {} while (comm_recv(NULL, NULL));
            stats.comm_send_wait++;
        }
        retry--;
    }
    stats.comm_send_err++;
    return false;
}

void comm_send(uint8_t addr, uint8_t cmd, uint16_t value)
{
    rs485_tx();
    _delay_us(100);

    uart1_putc(addr);
    uart1_putc(cmd);
    uart1_putc(value >> 8);
    uart1_putc(value & 0xFF);
    UCSR1A |= _BV(TXC1);
    uart1_putc(addr ^ cmd ^ (value >> 8) ^ (value & 0xFF));

    loop_until_bit_is_set(UCSR1A, TXC1);
    rs485_rx();
}


bool comm_is_ready(void)
{
    if (state != ST_ADDR) return false;
    for (uint8_t i = 0; i < 40; i++) {
        if (!rs485_rx_raw()) return false; // detect activity (low) on RXD
        _delay_us(10);
    }
    return true;
}


void comm_flush(void)
{
    while (!(uart1_getc() & UART_NO_DATA)) {}
    state = ST_ADDR;
}


bool comm_recv_ex(uint8_t tx_addr, uint8_t tx_cmd, uint16_t tx_value, uint16_t *rx_value)
{
    uint8_t retry = 5; // max. 5 pokusu x 20ms = celkem 100ms
    const uint16_t timeout = 20; // typicky se odpoved vejde do 7ms
    uint16_t timeout_ctr;
    uint8_t rx_cmd;

    while (retry) {
        if (comm_is_ready()) {
            ResetDelay(&timeout_ctr);
            comm_send(tx_addr, tx_cmd, tx_value);
            do {
                if (comm_recv(&rx_cmd, rx_value) && rx_cmd == tx_cmd) {
                    stats.comm_recv_ok++;
                    return true;
                }
            } while (!HasDelayElapsed(timeout, &timeout_ctr, false));
            stats.comm_recv_timeout++;
        } else {
            _delay_ms(timeout);
            do {} while (comm_recv(NULL, NULL));
            stats.comm_recv_wait++;
        }
        retry--;
    }
    stats.comm_recv_err++;
    return false;
}

bool comm_recv(uint8_t *rx_cmd, uint16_t *rx_value)
{
    static bool addr_ok;
    static uint8_t cmd, xor;
    static uint16_t value;
    static uint16_t comm_timeout;

    // timeout - od posledniho bajtu uplynulo prilis dlouho
    // agresivni nastaveni hat2: 500ms => 20ms
    if (HasDelayElapsed(20, &comm_timeout, false) && state != ST_ADDR) {
        stats.proto_timeout_err++;
        state = ST_ADDR;
    }

    uint16_t c = uart1_getc();
    while (!(c & UART_NO_DATA)) {
        ResetDelay(&comm_timeout);
        xor ^= c;

        switch (state) {
            case ST_ADDR:
            default:
                led_485(0);
                addr_ok = (c == ADDR_RESP_ID);
                state = ST_CMD;
                xor = c;
                break;

            case ST_CMD:
                led_485(1);
                cmd = c;
                state = ST_VALUE1;
                break;

            case ST_VALUE1:
                value = c << 8;
                state = ST_VALUE2;
                break;

            case ST_VALUE2:
                value |= c;
                state = ST_XOR;
                break;

            case ST_XOR:
                led_485(0);
                state = ST_ADDR;
                if (!addr_ok) stats.proto_addr_err++;
                if (xor != 0) stats.proto_xor_err++;
                if (addr_ok && xor == 0) {
                    if (rx_cmd) *rx_cmd = cmd;
                    if (rx_value) *rx_value = value;
                    stats.proto_rcvd++;
                    return true;
                }
                break;
        }

        c = uart1_getc();
    }

    return false;
}


void comm_init(void)
{
    uart1_init((UART_BAUD_SELECT_DOUBLE_SPEED(19200, F_CPU));
    rs485_init();
    rs485_rx();
    PORTD |= _BV(PD2); // pullup on RXD
}



#ifndef _HW_H
#define _HW_H

#define rs485_init()    DDRD |= _BV(PD4)
#define rs485_rx()      do { UCSR1B &= ~_BV(TXEN1); UCSR1B |= _BV(RXEN1); PORTD &= ~_BV(PD4); } while (0)
#define rs485_tx()      do { UCSR1B &= ~_BV(RXEN1); UCSR1B |= _BV(TXEN1); PORTD |=  _BV(PD4); } while (0)
#define rs485_rx_raw()  (PIND & _BV(PD2))

#define led_a(x)        do { if (x) PORTC |= _BV(PC7); else PORTC &= ~_BV(PC7); } while (0)
#define led_b(x)        do { if (x) PORTC |= _BV(PC6); else PORTC &= ~_BV(PC6); } while (0)
#define led_485(x)      do { if (x) PORTC |= _BV(PC5); else PORTC &= ~_BV(PC5); } while (0)
#define led_comm(x)     do { if (x) PORTC |= _BV(PC4); else PORTC &= ~_BV(PC4); } while (0)

// https://stackoverflow.com/questions/61179846/reversing-bits-in-a-byte-with-avr
static inline uint8_t reverse(uint8_t x)
{
    x = (((x & 0xaaU) >> 1) | ((x & 0x55U) << 1));
    x = (((x & 0xccU) >> 2) | ((x & 0x33U) << 2));
    x = (((x & 0xf0U) >> 4) | ((x & 0x0fU) << 4));
    return x;
}

#define set_outA(x)     PORTA = reverse(x) >> 1
#define set_outB(x)     PORTF = reverse(x) >> 1
#define get_in()        ((((uint8_t)~PINE & 0xC0) >> 6) | (((uint8_t)~PINB & 0xFC) >> 0))

#define OWInitHw()          { DDRD |= _BV(PD0) | _BV(PD5); }
#define OWStrongPullup(x)   (x ? (PORTD &= ~_BV(PD0)) : (PORTD |= _BV(PD0)))
#define OWSetLink(x)        (x ? (PORTD &= ~_BV(PD5)) : (PORTD |= _BV(PD5)))
#define OWGetLink()         (PIND & _BV(PD1) ? 1 : 0)

#endif

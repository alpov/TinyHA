#ifndef CHIPDEF_H
#define CHIPDEF_H

#include <avr/io.h>

#define SPM_REG SPMCSR

#define APP_END (FLASHEND - (BOOTSIZE * 2))

#if (SPM_PAGESIZE > UINT8_MAX)
typedef uint16_t pagebuf_t;
#else
typedef uint8_t pagebuf_t;
#endif

#if defined(__AVR_ATmega128__)
#include "mega128.h"

#else
#error "no definition for MCU available in chipdef.h"
#endif

#endif

#ifndef _COMM_H
#define _COMM_H

#define ADDR_RESP_ID    0xFF

#define GET_I_U_SOLAR   10
#define GET_I_U_BATT    11
#define GET_I_OUT_STATE 12

#define RESTART         250

typedef struct {
    uint32_t uptime;
    uint32_t cmd_all;
    uint32_t cmd_unknown;
    uint32_t proto_timeout_err;
    uint32_t proto_addr_err;
    uint32_t proto_xor_err;
    uint32_t proto_rcvd;
    uint32_t comm_send_ok;
    uint32_t comm_send_err;
    uint32_t comm_send_wait;
    uint32_t comm_recv_ok;
    uint32_t comm_recv_err;
    uint32_t comm_recv_wait;
    uint32_t comm_recv_timeout;
} commStats_t;

extern commStats_t stats;

extern bool comm_send_ex(uint8_t addr, uint8_t cmd, uint16_t value);
extern void comm_send(uint8_t addr, uint8_t cmd, uint16_t value);
extern bool comm_is_ready(void);
extern void comm_flush(void);
extern bool comm_recv_ex(uint8_t tx_addr, uint8_t tx_cmd, uint16_t tx_value, uint16_t *rx_value);
extern bool comm_recv(uint8_t *rx_cmd, uint16_t *rx_value);
extern void comm_init(void);

#endif

/* Between wifi.c and plat.c */
#pragma once
#include <stdbool.h>
void wifi_start(void);
void wifi_watch(void);
void wifi_forget(void);
bool wifi_linked(void);
void device_restart(void); /* in a moment, after saving what is waiting */

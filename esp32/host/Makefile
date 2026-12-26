# The bridge on a computer, for tests/t_esp.py. IDF_PATH: where ESP-IDF is (only cJSON comes from there)
J = $(IDF_PATH)/components/json/cJSON
bridge: host.c ../main/hub.c ../main/raw.c ../main/net.c ../main/tunnel.c ../main/trace.c ../main/setup.c ../main/core.h
	$(CC) -g -O1 -Wall -Wextra -Wno-unused-parameter $(SAN) -D_GNU_SOURCE -I$(J) -o $@ $(filter %.c,$^) $(J)/cJSON.c -lssl -lcrypto -lpthread -lm

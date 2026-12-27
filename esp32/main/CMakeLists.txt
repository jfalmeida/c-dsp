set(gz "${CMAKE_CURRENT_BINARY_DIR}/index.html.gz")
set(page "${CMAKE_CURRENT_LIST_DIR}/../../index.html")
if(DSP_EMU)
    set(page "${CMAKE_CURRENT_LIST_DIR}/../../tests/test.html")
endif()
if(DSP_EMU)
    set(machine ../host/emu.c)
else()
    set(machine wifi.c usb.c)
endif()
idf_component_register(SRCS plat.c ${machine} hub.c raw.c net.c tunnel.c trace.c setup.c
    INCLUDE_DIRS . PRIV_REQUIRES esp_psram bootloader_support json usb esp_wifi esp_netif esp_event nvs_flash app_update esp-tls mbedtls esp_timer esp_driver_gpio esp_app_format esp_eth pthread)
# The app travels inside the firmware, compressed
idf_build_get_property(python PYTHON)
add_custom_command(OUTPUT ${gz} DEPENDS ${page} VERBATIM
    COMMAND ${python} -c "import gzip,sys;open(sys.argv[2],'wb').write(gzip.compress(open(sys.argv[1],'rb').read(),9,mtime=0))" ${page} ${gz})
add_custom_target(page DEPENDS ${gz})
target_add_binary_data(${COMPONENT_LIB} ${gz} BINARY DEPENDS page)
target_compile_options(${COMPONENT_LIB} PRIVATE -D_GNU_SOURCE -Wall -Wextra -Wno-unused-parameter -Wno-missing-field-initializers)

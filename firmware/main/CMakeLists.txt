idf_component_register(
    SRCS "app_main.c" "pmu_client.c" "web_server.c" "json_build.c"
    INCLUDE_DIRS "."
    REQUIRES c37118 esp_http_server nvs_flash esp_netif esp_event
             esp_wifi protocol_examples_common
    # The phasor UI is embedded from the SAME file the desktop demo serves,
    # so there is one source of truth for the visualization.
    EMBED_FILES "../../webapp/index.html"
)

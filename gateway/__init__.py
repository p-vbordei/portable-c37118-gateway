"""The gateway / PDC: connects to a PMU, parses the binary stream, and
re-publishes decoded measurements as JSON over WebSocket. This is the part that
later becomes the ESP32-S3 firmware."""

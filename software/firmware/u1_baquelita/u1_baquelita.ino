/**
 * U1 Firmware - DOIT ESP32 DevKit v1 (Baquelita PCB)
 *
 * Peripherals driven directly by U1:
 *   - TB6612FNG dual motor driver (GPIO 25, 18, 19, 23, 5, 26, 27)
 *   - I2C0 (SDA=21, SCL=22): MPU6050 (0x68), Front VL53L0X (J5, 0x30), Rear VL53L0X (J6, 0x29)
 *   - 2S Battery ADC sense (GPIO34)
 *   - UART2 bridge to ESP32-S3 (GPIO16 RX2 / GPIO17 TX2 via J_BUS Pins 8 & 10)
 *
 * Arduino IDE settings:
 *   - Tools -> Board: "DOIT ESP32 DEVKIT V1"
 *   - Library Manager: install "Adafruit_VL53L0X"
 */

/*
 * ESP32-C3 as a USB to 3.3 V serial adapter for the router's console.
 *
 * GND to GND, and the pins marked RX and TX (GPIO 20 and 21) to those of
 * the router, in either order: both stay inputs until one of them shows
 * traffic.  That one is the router's TX; only then the other is driven.
 * Never connect 3V3 or 5V.
 *
 *   arduino-cli compile -u -p /dev/cu.usbmodem1101 \
 *       --fqbn esp32:esp32:esp32c3:CDCOnBoot=cdc tools/esp32c3_bridge
 *
 * Then tools/serial_term.py with that port.  Lines with [bridge] come from
 * here, everything else from the router.
 */
static const int PIN[2] = { 20, 21 };
static volatile uint32_t edges[2];
static int rx = -1;
static uint32_t said;

static void IRAM_ATTR edge0() { edges[0]++; }
static void IRAM_ATTR edge1() { edges[1]++; }

void setup() {
  Serial.setRxBufferSize(1024);
  Serial.setTxBufferSize(8192);
  Serial.begin(115200);
  Serial.setTxTimeoutMs(5);
  pinMode(PIN[0], INPUT);
  pinMode(PIN[1], INPUT);
  delay(300);
  attachInterrupt(PIN[0], edge0, FALLING);
  attachInterrupt(PIN[1], edge1, FALLING);
}

static void look() {
  uint32_t a = edges[0], b = edges[1];
  /* a character has at least one edge; noise on an open pin follows both */
  int r = a >= 40 && a > 4 * b ? 0 : b >= 40 && b > 4 * a ? 1 : -1;

  if (r < 0) {
    if (millis() - said > 3000) {
      said = millis();
      Serial.printf("[bridge] waiting: GPIO20 edges %lu level %d, GPIO21 edges %lu level %d\r\n",
          (unsigned long)a, digitalRead(20), (unsigned long)b, digitalRead(21));
    }
    return;
  }
  detachInterrupt(PIN[0]);
  detachInterrupt(PIN[1]);
  Serial1.setRxBufferSize(8192);
  Serial1.begin(115200, SERIAL_8N1, PIN[r], PIN[!r]);
  rx = r;
  Serial.printf("\r\n[bridge] router TX on GPIO%d, RX on GPIO%d\r\n", PIN[r], PIN[!r]);
}

void loop() {
  uint8_t b[256];
  int n;

  if (rx < 0) {
    while (Serial.available())
      Serial.read();
    look();
    return;
  }
  if ((n = Serial1.available()) > 0) {
    n = Serial1.read(b, min(n, (int)sizeof(b)));
    Serial.write(b, n);
  }
  while (Serial.available() && Serial1.availableForWrite())
    Serial1.write(Serial.read());
}

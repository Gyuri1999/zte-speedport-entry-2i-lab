/*
 * State of the Speedport on a small OLED (SSD1306 or SH1106 on I2C).
 *
 * The router answers http://<address>/api/screen when this is turned on in
 * its web interface (Ρυθμίσεις, Οθόνη ESP32).  No password of the router is
 * needed or stored here.  The Wi-Fi password is typed on a phone: on the
 * first start, or after holding the BOOT button for 4 seconds, this makes a
 * network of its own whose name and password are on the display; the page is
 * http://192.168.4.1/.
 *
 * BOOT, short: next page.
 *
 * Day and night it also tests the connection, over the Wi-Fi of the router:
 * an echo request a second to the router and to 1.1.1.1, a name at the
 * router's DNS every 10 s, a small page every minute.  Outages, a line every
 * 5 minutes, restarts of the router and, with the console connected, its
 * faults go into the flash of the ESP32: http://<address on the display>/
 *
 * Needs the library U8g2 and one of these boards:
 *   arduino-cli compile --fqbn esp32:esp32:esp32 tools/esp32_screen
 *   esp32:esp32:esp32s3:CDCOnBoot=cdc   esp32:esp32:esp32c3:CDCOnBoot=cdc
 *
 * On an ESP32-C3 it is the serial adapter for the console of the router at
 * the same time, as tools/esp32c3_bridge: GND to GND, GPIO 20 and 21 to RX
 * and TX in either order, nothing else (the order is kept; to change it,
 * erase the flash of the board).  Everything on USB is the console
 * then, so the commands below do not exist there.
 *
 * The pins of the display are looked for; if they are not found, type them
 * on the serial monitor (115200): "pins SDA SCL".  "setup" starts the setup.
 */
#include <WiFi.h>
#include <WebServer.h>
#include <DNSServer.h>
#include <Preferences.h>
#include <HTTPClient.h>
#include <Wire.h>
#include <U8g2lib.h>
#include <LittleFS.h>
#include <WiFiUdp.h>
#include <ping/ping_sock.h>
#include <time.h>
#include "screen.h"
#include "night.h"

#if CONFIG_IDF_TARGET_ESP32 || CONFIG_IDF_TARGET_ESP32S3
#define BUTTON 0
#else
#define BUTTON 9
#endif
#define POLL 2000               /* ms */
#define TURN 6000               /* ms for a page */

#if CONFIG_IDF_TARGET_ESP32C3
#define BRIDGE 1
#endif

struct Pins { int8_t sda, scl, rst, vext; };
static const Pins PINS[] = {
#if CONFIG_IDF_TARGET_ESP32S3
  { 17, 18, 21, 36 },           /* Heltec V3 */
  { 8, 9, -1, -1 }, { 5, 6, -1, -1 }, { 41, 42, -1, -1 }, { 18, 17, -1, -1 },
#elif CONFIG_IDF_TARGET_ESP32
  { 21, 22, -1, -1 }, { 5, 4, -1, -1 },
  { 4, 15, 16, -1 },            /* Heltec V2, TTGO LoRa */
#else
  { 5, 6, -1, -1 }, { 8, 9, -1, -1 }, { 6, 7, -1, -1 }, { 22, 23, -1, -1 },
#endif
};
enum { T_SSD1306, T_SH1106, T_32, T_72, T_COUNT };
static const char *const TYPES[] = { "SSD1306 128x64 (0,96\")", "SH1106 128x64 (1,3\")",
  "SSD1306 128x32", "SSD1306 72x40 (0,42\")" };

static Preferences prefs;
static WebServer web(80);
static DNSServer dns;
static U8G2 *oled;
static Model m;
static int addr, type;
static uint32_t nextPoll, nextDraw, turned, stateAt, lastAt, wifiAt;
static uint64_t lastRx, lastTx;
static int fails;
static bool have;

/* ---- the log ---- */

#define LOGMAX 300000           /* bytes; then /log.txt becomes /old.txt */
static SemaphoreHandle_t loglock;
static bool logok;
static Probe pGw = { "router" }, pNet = { "internet" }, pDns = { "DNS" }, pWeb = { "σελίδα" };
static uint32_t started5, restarts, drops, lines, linesAt;
static long lastUptime;

static void note(const char *what) {
  char t[24];
  time_t now = time(nullptr);
  if (!logok) return;
  xSemaphoreTake(loglock, portMAX_DELAY);
  if (millis() - linesAt > 60000) { linesAt = millis(); lines = 0; }
  if (lines++ < 40) {                           /* a storm must not wear the flash */
    if (now > 1700000000) { struct tm tm; localtime_r(&now, &tm); strftime(t, sizeof(t), "%d/%m %H:%M:%S", &tm); }
    else snprintf(t, sizeof(t), "+%lu s", (unsigned long)(millis() / 1000));
    File f = LittleFS.open("/log.txt", "a");
    if (f) {
      f.printf("%s  %s\n", t, what);
      size_t size = f.size();
      f.close();
      if (size > LOGMAX) { LittleFS.remove("/old.txt"); LittleFS.rename("/log.txt", "/old.txt"); }
    }
  }
  xSemaphoreGive(loglock);
}

#ifdef BRIDGE
/* ---- the console of the router ---- */

static const int LINE[2] = { 20, 21 };
static volatile uint32_t edges[2];
static void IRAM_ATTR edge0() { edges[0]++; }
static void IRAM_ATTR edge1() { edges[1]++; }

/*
 * tools/esp32_wifi.py: Ctrl-A "wifi" Ctrl-A name Ctrl-A passphrase Ctrl-D
 * from the computer.  It is kept here and never goes on to the router.
 */
static bool command(char c) {
  static char l[120];
  static int n = -1;

  if (n < 0) {
    if (c != 1) return false;
    n = 0;
    return true;
  }
  if (c != 4) {
    if (n < (int)sizeof(l) - 1) l[n++] = c;
    return true;
  }
  l[n] = '\0';
  n = -1;
  char *name = strchr(l, 1), *pass = name ? strchr(name + 1, 1) : nullptr;
  bool ok = false;
  if (pass != nullptr) {
    *name++ = '\0';
    *pass++ = '\0';
    size_t a = strlen(name), b = strlen(pass);
    ok = strcmp(l, "wifi") == 0 && a >= 1 && a <= 32 && b >= 8 && b <= 63;
  }
  if (ok) {
    Preferences w;
    w.begin("screen", false);
    w.putString("ssid", name);
    w.putString("pass", pass);
    w.end();
  }
  memset(l, 0, sizeof(l));
  Serial.printf("\r\n[screen] Wi-Fi %s\r\n", ok ? "saved" : "not understood");
  if (ok) { delay(500); ESP.restart(); }
  return true;
}

/* a task of its own: the requests of the display may take seconds */
static void bridge(void *) {
  uint8_t b[256];
  static char line[160];
  size_t len = 0;
  Preferences mine;
  mine.begin("bridge", false);
  int n, saved = mine.getInt("rx", -1), r = saved;     /* as last time */

  pinMode(LINE[0], INPUT);
  pinMode(LINE[1], INPUT);
  delay(300);
  attachInterrupt(LINE[0], edge0, FALLING);
  attachInterrupt(LINE[1], edge1, FALLING);
  /* both are inputs until one of them shows traffic: the router's TX */
  while (r < 0) {
    uint32_t p = edges[0], q = edges[1];
    r = p >= 12 && p > 4 * q ? 0 : q >= 12 && q > 4 * p ? 1 : -1;
    while (Serial.available()) command((char)Serial.read());
    delay(2);
  }
  detachInterrupt(LINE[0]);
  detachInterrupt(LINE[1]);
  if (r != saved) mine.putInt("rx", r);
  Serial1.setRxBufferSize(16384);
  Serial1.begin(115200, SERIAL_8N1, LINE[r], LINE[!r]);
  Serial.printf("\r\n[bridge] router TX on GPIO%d, RX on GPIO%d\r\n", LINE[r], LINE[!r]);
  for (;;) {
    bool any = false;
    while ((n = Serial1.available()) > 0) {
      n = Serial1.read(b, min(n, (int)sizeof(b)));
      Serial.write(b, n);
      for (int i = 0; i < n; i++)
        if (console_char((char)b[i], line, sizeof(line), &len)) {
          char s[180];
          snprintf(s, sizeof(s), "κονσόλα: %s", line);
          note(s);
        }
      any = true;
    }
    while (Serial.available() && Serial1.availableForWrite()) {
      char c = Serial.read();
      if (!command(c)) Serial1.write(c);
      any = true;
    }
    if (!any) delay(1); else taskYIELD();
  }
}
#endif

/* ---- display ---- */

static bool tryPins(const Pins &p) {
  if (p.vext >= 0) { pinMode(p.vext, OUTPUT); digitalWrite(p.vext, LOW); delay(60); }
  if (p.rst >= 0) {
    pinMode(p.rst, OUTPUT); digitalWrite(p.rst, LOW); delay(20);
    digitalWrite(p.rst, HIGH); delay(20);
  }
  Wire.begin(p.sda, p.scl, 100000);
  Wire.setTimeOut(20);
  for (int a = 0x3c; a <= 0x3d; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) { addr = a; return true; }
  }
  Wire.end();
  return false;
}

static void displayStart() {
  Pins p = { (int8_t)prefs.getInt("sda", -1), (int8_t)prefs.getInt("scl", -1), -1, -1 };
  bool found = p.sda >= 0 && tryPins(p);
  for (size_t i = 0; !found && i < sizeof(PINS) / sizeof(PINS[0]); i++) {
    p = PINS[i];
    found = tryPins(p);
  }
  if (!found) {
    Serial.println("Δεν βρέθηκε οθόνη. Γράψε: pins SDA SCL");
    return;
  }
  Wire.end();
#if CONFIG_IDF_TARGET_ESP32C3
  int guess = p.sda == 5 && p.scl == 6 ? T_72 : T_SSD1306;      /* the 0.42" boards */
#else
  int guess = T_SSD1306;
#endif
  type = prefs.getInt("type", guess);
  uint8_t r = p.rst >= 0 ? p.rst : U8X8_PIN_NONE;
  switch (type) {
  case T_SH1106: oled = new U8G2_SH1106_128X64_NONAME_F_HW_I2C(U8G2_R0, r, p.scl, p.sda); break;
  case T_32: oled = new U8G2_SSD1306_128X32_UNIVISION_F_HW_I2C(U8G2_R0, r, p.scl, p.sda); break;
  case T_72: oled = new U8G2_SSD1306_72X40_ER_F_HW_I2C(U8G2_R0, r, p.scl, p.sda); break;
  default: oled = new U8G2_SSD1306_128X64_NONAME_F_HW_I2C(U8G2_R0, r, p.scl, p.sda); break;
  }
  oled->setI2CAddress(addr * 2);
  oled->begin();
  oled->setBusClock(400000);
  oled->setContrast(prefs.getInt("light", 160));
  if (prefs.getBool("flip", false))
    oled->setDisplayRotation(U8G2_R2);
  Serial.printf("Οθόνη: SDA %d SCL %d, διεύθυνση 0x%02x, %s\n", p.sda, p.scl, addr, TYPES[type]);
}

static void draw() {
  m.tick++;
  if (oled == nullptr) return;
  screen_draw(oled->getU8g2(), &m);
  oled->sendBuffer();
}

/* ---- setup on a phone ---- */

static String esc(const String &s) {
  String o;
  for (char c : s)
    switch (c) {
    case '&': o += "&amp;"; break;
    case '<': o += "&lt;"; break;
    case '>': o += "&gt;"; break;
    case '"': o += "&quot;"; break;
    default: o += c;
    }
  return o;
}

static void setupPage() {
  static String nets;
  if (nets.length() == 0) {
    int n = WiFi.scanNetworks();
    for (int i = 0; i < n; i++)
      if (WiFi.SSID(i).length() > 0)
        nets += "<option value=\"" + esc(WiFi.SSID(i)) + "\">";
    WiFi.scanDelete();
  }
  String h = "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
    "<title>Οθόνη Speedport</title><style>body{font:17px system-ui;margin:0 auto;max-width:26em;padding:1em;"
    "background:#1b1512;color:#f3e9df}input,select,button{font:inherit;width:100%;box-sizing:border-box;padding:.6em;"
    "margin:.3em 0 1em;border-radius:.5em;border:1px solid #6b5647;background:#2a211c;color:inherit}"
    "button{background:#ef9455;color:#1b1512;border:0}</style><h2>Οθόνη Speedport</h2><form method=post action=/save>"
    "Wi-Fi του Speedport<input name=ssid list=n required maxlength=32 value=\"" + esc(prefs.getString("ssid", "")) +
    "\"><datalist id=n>" + nets + "</datalist>Κωδικός Wi-Fi<input name=pass type=password maxlength=63 placeholder='" +
    (prefs.isKey("ssid") ? "κενό = ο ίδιος" : "") + "'>Οθόνη<select name=type>";
  for (int i = 0; i < T_COUNT; i++)
    h += "<option value=" + String(i) + (i == type ? " selected>" : ">") + TYPES[i] + "</option>";
  h += "</select>Φωτεινότητα (1-255)<input name=light type=number min=1 max=255 value=" + String(prefs.getInt("light", 160)) +
    "><label><input name=flip type=checkbox style='width:auto' " + (prefs.getBool("flip", false) ? "checked" : "") +
    "> Ανάποδα</label><button>Αποθήκευση</button></form>";
  web.send(200, "text/html; charset=utf-8", h);
}

static void setupSave() {
  String ssid = web.arg("ssid"), pass = web.arg("pass");
  int t = web.arg("type").toInt(), l = web.arg("light").toInt();
  if (ssid.length() == 0 || ssid.length() > 32 || (pass.length() > 0 && pass.length() < 8) ||
      t < 0 || t >= T_COUNT) {
    web.send(400, "text/html; charset=utf-8", "<meta charset=utf-8>Έλεγξε το όνομα και τον κωδικό (8 έως 63 χαρακτήρες). <a href=/>Πίσω</a>");
    return;
  }
  if (pass.length() > 0 || ssid != prefs.getString("ssid", ""))
    prefs.putString("pass", pass);
  prefs.putString("ssid", ssid);
  prefs.putInt("type", t);
  prefs.putInt("light", constrain(l, 1, 255));
  prefs.putBool("flip", web.hasArg("flip"));
  web.send(200, "text/html; charset=utf-8", "<meta charset=utf-8>Αποθηκεύτηκε. Η οθόνη ξεκινά ξανά και συνδέεται.");
  delay(800);
  ESP.restart();
}

static void setupStart() {
  m.net = NET_SETUP;
  strcpy(m.ap, "SP-screen");
  snprintf(m.pass, sizeof(m.pass), "%08lu", (unsigned long)(esp_random() % 100000000UL));
  WiFi.disconnect(true);
  WiFi.mode(WIFI_AP_STA);       /* STA for the list of networks */
  WiFi.softAP(m.ap, m.pass);
  dns.start(53, "*", WiFi.softAPIP());
  web.on("/", setupPage);
  web.on("/save", HTTP_POST, setupSave);
  web.onNotFound([] { web.sendHeader("Location", "http://192.168.4.1/"); web.send(302); });
  web.begin();
  Serial.println("Ρύθμιση: δίκτυο SP-screen, ο κωδικός είναι στην οθόνη, http://192.168.4.1/");
  if (oled == nullptr) Serial.printf("κωδικός %s\n", m.pass);
}

/* ---- tests of the connection ---- */

static void tell(Probe &p, bool ok, uint32_t ms) {
  char b[100];
  if (probe_add(&p, ok, ms, millis(), b, sizeof(b))) note(b);
}

static void echoOk(esp_ping_handle_t h, void *arg) {
  uint32_t ms = 0;
  esp_ping_get_profile(h, ESP_PING_PROF_TIMEGAP, &ms, sizeof(ms));
  tell(*(Probe *)arg, true, ms);
}
static void echoLost(esp_ping_handle_t, void *arg) { tell(*(Probe *)arg, false, 0); }

static esp_ping_handle_t echo(IPAddress to, Probe *p) {
  esp_ping_config_t c = ESP_PING_DEFAULT_CONFIG();
  esp_ping_callbacks_t cb = { p, echoOk, echoLost, nullptr };
  esp_ping_handle_t h = nullptr;
  ip_addr_t a = {};
  IP_ADDR4(&a, to[0], to[1], to[2], to[3]);
  c.target_addr = a;
  c.count = ESP_PING_COUNT_INFINITE;
  c.timeout_ms = 1000;
  c.task_stack_size = 6144;                     /* the callbacks write the log */
  if (esp_ping_new_session(&c, &cb, &h) != ESP_OK) return nullptr;
  esp_ping_start(h);
  return h;
}

/* a name at the router itself: one question, one second */
static bool askDns(IPAddress server, uint32_t *ms) {
  static const uint8_t q[] = { 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 7, 'e', 'x', 'a', 'm', 'p', 'l', 'e', 3, 'c', 'o', 'm', 0, 0, 1, 0, 1 };
  uint8_t b[sizeof(q)], a[64];
  uint16_t id = esp_random();
  WiFiUDP u;
  memcpy(b, q, sizeof(q));
  b[0] = id >> 8; b[1] = id;
  if (!u.begin(20000 + id % 20000)) return false;
  uint32_t t = millis();
  u.beginPacket(server, 53); u.write(b, sizeof(b)); u.endPacket();
  bool ok = false;
  while (!ok && millis() - t < 2000) {
    if (u.parsePacket() >= 12 && u.read(a, sizeof(a)) >= 12) ok = a[0] == b[0] && a[1] == b[1] && (a[3] & 15) == 0;
    else vTaskDelay(pdMS_TO_TICKS(3));
  }
  u.stop();
  *ms = millis() - t;
  return ok;
}

static void night(void *) {
  esp_ping_handle_t g = nullptr, n = nullptr;
  uint32_t dnsAt = 0, webAt = 0;
  bool was = false;
  char a[60], b[60], c[60], d[60], l[320];

  for (;;) {
    bool on = WiFi.status() == WL_CONNECTED;
    if (on && !was) {
      snprintf(l, sizeof(l), "Wi-Fi: συνδέθηκε, σήμα %d dBm", WiFi.RSSI());
      note(l);
      g = echo(WiFi.gatewayIP(), &pGw);
      n = echo(IPAddress(1, 1, 1, 1), &pNet);
      started5 = millis();
    } else if (!on && was) {
      if (g) { esp_ping_stop(g); esp_ping_delete_session(g); g = nullptr; }
      if (n) { esp_ping_stop(n); esp_ping_delete_session(n); n = nullptr; }
      drops++;
      note("Wi-Fi: ΧΑΘΗΚΕ η σύνδεση με το router");
    }
    was = on;
    uint32_t now = millis(), ms = 0;
    if (on && now - dnsAt >= 10000) { dnsAt = now; bool ok = askDns(WiFi.gatewayIP(), &ms); tell(pDns, ok, ms); }
    if (on && now - webAt >= 60000) {
      webAt = now;
      HTTPClient h;
      h.setConnectTimeout(4000); h.setTimeout(4000);
      h.begin("http://connectivitycheck.gstatic.com/generate_204");
      uint32_t t = millis();
      int code = h.GET();
      h.end();
      tell(pWeb, code == 204, millis() - t);
    }
    if (on && now - started5 >= 300000) {
      started5 = now;
      probe_line(&pGw, a, sizeof(a)); probe_line(&pNet, b, sizeof(b));
      probe_line(&pDns, c, sizeof(c)); probe_line(&pWeb, d, sizeof(d));
      snprintf(l, sizeof(l), "5 λεπτά: %s, %s, %s, %s, σήμα %d dBm", a, b, c, d, WiFi.RSSI());
      note(l);
    }
    vTaskDelay(pdMS_TO_TICKS(200));
  }
}

static void nightRow(String &h, const Probe &p) {
  char b[200];
  snprintf(b, sizeof(b), "<tr><td>%s<td>%lu<td>%lu (%.2f%%)<td>%lu<td>%lu s</tr>", p.name, (unsigned long)p.all,
    (unsigned long)p.alllost, p.all ? 100.0 * p.alllost / p.all : 0.0, (unsigned long)p.outages, (unsigned long)(p.outms / 1000));
  h += b;
}

static void nightPage() {
  char b[200];
  String h = "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Speedport</title>"
    "<style>body{font:16px system-ui;margin:0 auto;max-width:50em;padding:1em;background:#1b1512;color:#f3e9df}"
    "td,th{padding:.4em .8em .4em 0;text-align:left}a{color:#ef9455}</style><h2>Δοκιμή σύνδεσης</h2><table>"
    "<tr><th>τι<th>δοκιμές<th>χάθηκαν<th>διακοπές<th>σύνολο</tr>";
  nightRow(h, pGw); nightRow(h, pNet); nightRow(h, pDns); nightRow(h, pWeb);
  snprintf(b, sizeof(b), "</table><p>Τρέχει %lu λεπτά. Επανεκκινήσεις του router: %lu. Το Wi-Fi χάθηκε %lu φορές.</p>",
    (unsigned long)(millis() / 60000), (unsigned long)restarts, (unsigned long)drops);
  h += b;
  h += "<p><a href=/log>Καταγραφή</a> · <a href=/old>παλιότερη</a></p>";
  web.send(200, "text/html; charset=utf-8", h);
}

static void sendLog(const char *path) {
  xSemaphoreTake(loglock, portMAX_DELAY);
  File f = LittleFS.open(path, "r");
  if (f) { web.streamFile(f, "text/plain; charset=utf-8"); f.close(); }
  else web.send(404, "text/plain; charset=utf-8", "Δεν υπάρχει ακόμη.");
  xSemaphoreGive(loglock);
}

static void nightStart() {
  configTzTime("EET-2EEST,M3.5.0/3,M10.5.0/4", "pool.ntp.org", "time.cloudflare.com");
  web.on("/", nightPage);
  web.on("/log", [] { sendLog("/log.txt"); });
  web.on("/old", [] { sendLog("/old.txt"); });
  web.begin();
  xTaskCreate(night, "night", 8192, nullptr, 1, nullptr);
}

/* ---- the router ---- */

/* the number after "name": in the answer */
static bool num(const String &s, const char *name, int64_t *v) {
  String k = String("\"") + name + "\":";
  int i = s.indexOf(k);
  if (i < 0) return false;
  *v = strtoll(s.c_str() + i + k.length(), nullptr, 10);
  return true;
}

static void setInet(int v) {
  if (!have || v != m.inet) stateAt = millis();
  m.inet = v;
}

static void poll() {
  if (WiFi.status() != WL_CONNECTED) {
    m.net = NET_JOINING;
    have = false;
    if (millis() - wifiAt > 20000) { WiFi.reconnect(); wifiAt = millis(); }
    return;
  }
  wifiAt = millis();
  /* the router is whoever gives us the way out, whatever its address */
  HTTPClient h;
  h.setConnectTimeout(1500);
  h.setTimeout(1500);
  h.begin("http://" + WiFi.gatewayIP().toString() + "/api/screen");
  int code = h.GET();
  if (code == 404 || code == 401 || code == 403) { m.net = NET_OFF; have = false; h.end(); return; }
  String s = code == 200 ? h.getString() : String();
  h.end();
  int64_t v, rx, tx;
  if (code != 200 || !num(s, "inet", &v) || !num(s, "rx", &rx) || !num(s, "tx", &tx)) {
    if (++fails >= 3) { m.net = NET_NOANSWER; have = false; }
    return;
  }
  fails = 0;
  setInet((int)v);
  m.net = NET_OK;
  if (num(s, "wifi", &v)) m.wifi = (int)v;
  if (num(s, "clients", &v)) m.clients = (int)v;
  if (num(s, "cpu", &v)) m.cpu = (int)v;
  if (num(s, "mem", &v)) m.mem = (int)v;
  if (num(s, "ver", &v)) m.ver = (int)v;
  if (num(s, "upd", &v)) m.upd = v < 100 ? (int)v : -1;
  if (num(s, "uptime", &v)) {
    /* the clock of the router is set by NTP after a start: allow for that */
    if (lastUptime > 0 && v + 30 < lastUptime) { restarts++; note("το router ΞΕΚΙΝΗΣΕ ΑΠΟ ΤΗΝ ΑΡΧΗ"); }
    lastUptime = (long)v;
    m.uptime = (long)v;
  }
  uint32_t now = millis(), dt = now - lastAt;
  if (have && dt > 0 && dt < 30000 && (uint64_t)rx >= lastRx && (uint64_t)tx >= lastTx) {
    m.down = (rx - lastRx) * 8.0f / dt;         /* bytes, ms: kbit/s */
    m.up = (tx - lastTx) * 8.0f / dt;
    memmove(m.hist, m.hist + 1, sizeof(m.hist) - sizeof(m.hist[0]));
    m.hist[HIST - 1] = m.down;
  }
  lastRx = rx; lastTx = tx; lastAt = now; have = true;
}

/* ---- */

static void button() {
  static uint32_t since;
  static bool was;
  bool on = digitalRead(BUTTON) == LOW;
  if (on && !was) since = millis();
  if (on && m.net != NET_SETUP && millis() - since > 4000) setupStart();
  if (!on && was && millis() - since > 30 && millis() - since < 1500) {
    m.page = (m.page + 1) % PAGES;
    turned = millis() + 20000;                  /* stays for a while */
  }
  was = on;
}

static void console() {
#ifndef BRIDGE
  static String l;
  while (Serial.available()) {
    char c = Serial.read();
    if (c != '\n' && c != '\r') { if (l.length() < 40) l += c; continue; }
    int a, b;
    if (sscanf(l.c_str(), "pins %d %d", &a, &b) == 2 && a >= 0 && a < 49 && b >= 0 && b < 49 && a != b) {
      prefs.putInt("sda", a); prefs.putInt("scl", b); ESP.restart();
    } else if (l == "setup" && m.net != NET_SETUP) setupStart();
    l = "";
  }
#endif
}

void setup() {
  loglock = xSemaphoreCreateMutex();
  logok = LittleFS.begin(true);
#ifdef BRIDGE
  Serial.setRxBufferSize(1024);
  Serial.setTxBufferSize(8192);
#endif
  Serial.begin(115200);
#ifdef BRIDGE
  Serial.setTxTimeoutMs(5);
  xTaskCreate(bridge, "bridge", 4096, nullptr, 3, nullptr);
#endif
  delay(300);
  pinMode(BUTTON, INPUT_PULLUP);
  prefs.begin("screen", false);
  m.upd = -1;
  displayStart();
  if (!prefs.isKey("ssid")) { setupStart(); return; }
  m.net = NET_JOINING;
  WiFi.mode(WIFI_STA);
  WiFi.setHostname("speedport-screen");
  WiFi.setAutoReconnect(true);
  WiFi.begin(prefs.getString("ssid").c_str(), prefs.getString("pass", "").c_str());
  wifiAt = millis();
  char b[60];
  snprintf(b, sizeof(b), "το ESP32 ξεκίνησε (αιτία %d)", (int)esp_reset_reason());
  note(b);
  nightStart();
}

void loop() {
  uint32_t now = millis();
  button();
  console();
  if (m.net == NET_SETUP) { dns.processNextRequest(); web.handleClient(); }
  else {
    web.handleClient();
    if ((int32_t)(now - nextPoll) >= 0) {
      poll();
      nextPoll = millis() + POLL;
      IPAddress me = WiFi.localIP();
      snprintf(m.me, sizeof(m.me), "%u.%u", me[2], me[3]);
      snprintf(m.me0, sizeof(m.me0), "%u.%u.", me[0], me[1]);
      m.lost = pNet.all ? 100.0f * pNet.alllost / pNet.all : 0;
      m.outages = pNet.outages;
    }
  }
  m.since = (millis() - stateAt) / 1000;
  if ((int32_t)(now - turned) > TURN) { m.page = (m.page + 1) % PAGES; turned = now; }
  if ((int32_t)(now - nextDraw) >= 0) { draw(); nextDraw = now + 250; }
  delay(5);
}

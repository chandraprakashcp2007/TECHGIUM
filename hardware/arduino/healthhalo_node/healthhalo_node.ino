// HEALTHHALO bench node for Arduino Uno. Protocol and wiring: docs/hardware.md
// LOW-VOLTAGE RESISTOR TEST CIRCUIT ONLY. Never connect a lithium cell or battery pack.
//
// A0: supply voltage through a divider. A1: low-side shunt voltage. Both must stay within 0-5 V.

const char DEVICE[] = "uno-1";
const unsigned long PERIOD_MS = 250;

// Set these from your own multimeter readings, not from the resistor colour bands.
const float VREF_MV = 5000.0;      // measured voltage on the 5V pin
const float DIVIDER = 2.0;         // (R1 + R2) / R2
const float SHUNT_OHM = 10.0;
const int SAMPLES = 16;

unsigned long sequence = 0;
unsigned long nextSample = 0;

float readMillivolts(int pin) {
  analogRead(pin);                 // let the multiplexer settle
  long sum = 0;
  for (int k = 0; k < SAMPLES; k++) sum += analogRead(pin);
  return sum * VREF_MV / (1024.0 * SAMPLES);
}

void setup() {
  Serial.begin(115200);
  nextSample = millis();
}

void loop() {
  if ((long)(millis() - nextSample) < 0) return;
  nextSample += PERIOD_MS;

  unsigned long now = millis();
  float shunt = readMillivolts(A1);
  float supply = readMillivolts(A0) * DIVIDER;
  char volts[12], amps[12], body[72];
  dtostrf(supply - shunt, 1, 2, volts);        // voltage across the load
  dtostrf(shunt / SHUNT_OHM, 1, 2, amps);      // mV / ohm = mA

  // No temperature sensor is fitted, so the field is NA. Never send a made-up value.
  snprintf(body, sizeof(body), "HH1,%s,%lu,%lu,%s,%s,NA,-", DEVICE, sequence++, now, volts, amps);
  byte sum = 0;
  for (const char *c = body; *c; c++) sum ^= (byte)*c;
  char tail[6];
  snprintf(tail, sizeof(tail), "*%02X", sum);
  Serial.print('$');
  Serial.print(body);
  Serial.println(tail);
}

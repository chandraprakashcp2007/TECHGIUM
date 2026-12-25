// HEALTHHALO sensor node for Arduino Uno: INA219, DS18B20 and an NTC thermistor.
// DESIGNED - NOT PHYSICALLY VALIDATED. Wiring, calibration and protocol: docs/hardware.md
// LOW-VOLTAGE RESISTOR TEST CIRCUIT ONLY. Never connect a lithium cell or battery pack.
//
// Library needed: OneWire (Library Manager). Wire comes with the Arduino IDE.

#include <OneWire.h>
#include <Wire.h>

const char DEVICE[] = "uno-1";
const char CALIBRATION[] = "none";      // name of your calibration record, for example cal-2027-01-15
const unsigned long PERIOD_MS = 250;

// Correction from your own reference meter: true = GAIN * measured + OFFSET.
const float VOLT_GAIN = 1.0, VOLT_OFFSET_MV = 0.0;
const float AMP_GAIN = 1.0, AMP_OFFSET_MA = 0.0;

const byte INA219 = 0x40;
const float SHUNT_OHM = 0.1;            // marked R100 on common boards
const byte ONE_WIRE_PIN = 2;
const byte NTC_PIN = A2;
const float NTC_SERIES_OHM = 10000.0;   // resistor from 5 V to A2
const float NTC_OHM_25C = 10000.0;      // from the NTC datasheet
const float NTC_BETA = 3950.0;          // from the NTC datasheet

OneWire bus(ONE_WIRE_PIN);
byte probe[8];
bool probeFound = false;
bool converting = false;
bool temperatureOk = false;
float temperatureC = 0;
unsigned long convertStarted = 0;
unsigned long sequence = 0;
unsigned long statusSequence = 0;
unsigned long nextSample = 0;

bool writeRegister(byte reg, unsigned int value) {
  Wire.beginTransmission(INA219);
  Wire.write(reg);
  Wire.write(highByte(value));
  Wire.write(lowByte(value));
  return Wire.endTransmission() == 0;
}

bool readRegister(byte reg, unsigned int &value) {
  Wire.beginTransmission(INA219);
  Wire.write(reg);
  if (Wire.endTransmission() != 0) return false;
  if (Wire.requestFrom(INA219, (byte)2) != 2) return false;
  value = (unsigned int)Wire.read() << 8;
  value |= (unsigned int)Wire.read();
  return true;
}

// 16 V range, 40 mV shunt range (400 mA with 0.1 ohm), 16-sample averaging, continuous.
bool configureCurrentSensor() { return writeRegister(0x00, 0x0667); }

bool readCurrentSensor(float &millivolts, float &milliamps) {
  unsigned int config, rawBus, rawShunt;
  // A power dip resets the chip to other settings, so check them on every reading.
  if (!readRegister(0x00, config)) return false;
  if (config != 0x0667) { configureCurrentSensor(); return false; }
  if (!readRegister(0x02, rawBus) || !readRegister(0x01, rawShunt)) return false;
  if (rawBus & 0x0001) return false;                       // the chip reports an overflow
  int shunt = (int)rawShunt;                               // signed, 10 uV per step
  if (shunt >= 4000 || shunt <= -4000) return false;       // at the end of the 40 mV range
  millivolts = (rawBus >> 3) * 4.0 * VOLT_GAIN + VOLT_OFFSET_MV;
  milliamps = shunt * 0.01 / SHUNT_OHM * AMP_GAIN + AMP_OFFSET_MA;
  return true;
}

// One conversion takes 750 ms, so it runs in the background.
void updateProbe() {
  if (converting && millis() - convertStarted < 800) return;
  if (converting) {
    converting = false;
    temperatureOk = false;
    byte data[9];
    if (bus.reset()) {
      bus.select(probe);
      bus.write(0xBE);
      for (byte k = 0; k < 9; k++) data[k] = bus.read();
      int raw = (int)(((unsigned int)data[1] << 8) | data[0]);
      bool blank = true;                                   // a shorted wire reads as all zeros
      for (byte k = 0; k < 9; k++) if (data[k]) blank = false;
      // 85 C (raw 1360) is the power-on value: no conversion has happened.
      if (!blank && OneWire::crc8(data, 8) == data[8] && raw != 1360) {
        temperatureC = raw / 16.0;
        temperatureOk = true;
      }
    }
    if (!temperatureOk) probeFound = false;                // search again, it may be reconnected
  }
  if (!probeFound) {
    bus.reset_search();
    probeFound = bus.search(probe) && OneWire::crc8(probe, 7) == probe[7] && probe[0] == 0x28;
  }
  if (probeFound && bus.reset()) {
    bus.select(probe);
    bus.write(0x44);
    converting = true;
    convertStarted = millis();
  }
}

// The divider uses the converter's own 5 V reference, so the supply voltage cancels out.
bool readNtc(float &celsius) {
  analogRead(NTC_PIN);
  long sum = 0;
  for (byte k = 0; k < 16; k++) sum += analogRead(NTC_PIN);
  float level = sum / 16.0;
  if (level < 20 || level > 1003) return false;            // shorted or not connected
  float ohm = NTC_SERIES_OHM * level / (1023.0 - level);
  celsius = 1.0 / (1.0 / 298.15 + log(ohm / NTC_OHM_25C) / NTC_BETA) - 273.15;
  return true;
}

// A reading that was not taken is sent as NA, never as a made-up value.
void number(char *out, bool ok, float value, byte digits) {
  if (ok) dtostrf(value, 1, digits, out);
  else strcpy(out, "NA");
}

void sendLine(const char *body) {
  byte sum = 0;
  for (const char *c = body; *c; c++) sum ^= (byte)*c;
  char tail[4];
  snprintf(tail, sizeof(tail), "*%02X", sum);
  Serial.print('$');
  Serial.print(body);
  Serial.println(tail);
}

void setup() {
  Serial.begin(115200);
  Wire.begin();
  Wire.setWireTimeout(3000, true);                         // a stuck bus must not stop the node
  configureCurrentSensor();
  nextSample = millis();
}

void loop() {
  updateProbe();
  if ((long)(millis() - nextSample) < 0) return;
  nextSample += PERIOD_MS;

  unsigned long now = millis();
  float millivolts = 0, milliamps = 0, ntc = 0;
  bool currentOk = readCurrentSensor(millivolts, milliamps);
  char volts[14], amps[14], degrees[14], body[100];
  number(volts, currentOk, millivolts, 2);
  number(amps, currentOk, milliamps, 2);
  number(degrees, temperatureOk, temperatureC * 100, 0);
  snprintf(body, sizeof(body), "HH1,%s,%lu,%lu,%s,%s,%s,-", DEVICE, sequence, now, volts, amps, degrees);
  sendLine(body);

  if (sequence++ % 4 == 0) {
    bool ntcOk = readNtc(ntc);
    number(degrees, ntcOk, ntc * 100, 0);
    snprintf(body, sizeof(body), "HH2,%s,%lu,%s,%s,%s,%s", DEVICE, statusSequence++, degrees,
             currentOk ? "OK" : "FAIL", temperatureOk ? "OK" : "FAIL", CALIBRATION);
    sendLine(body);
  }
}

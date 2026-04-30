import RPi.GPIO as GPIO
import Adafruit_DHT
import smbus
import time
import json
import requests
from datetime import datetime

SERVER_URL = "https://reburial-scallop-everyday.ngrok-free.dev/logs/add"

LATITUDE = 50.6166
LONGITUDE = 26.2531

DHT_SENSOR = Adafruit_DHT.DHT11
DHT_PIN = 4
RED_PIN = 17
GREEN_PIN = 27
BLUE_PIN = 22
BUZZER_PIN = 23
SOIL_PIN = 24
BH1750_ADDR = 0x23

GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)
for pin in [RED_PIN, GREEN_PIN, BLUE_PIN, BUZZER_PIN]:
    GPIO.setup(pin, GPIO.OUT)

buzzer_pwm = GPIO.PWM(BUZZER_PIN, 1000)

GPIO.setup(SOIL_PIN, GPIO.IN)
bus = smbus.SMBus(1)


def set_leds(r, g, b):
    GPIO.output(RED_PIN, r)
    GPIO.output(GREEN_PIN, g)
    GPIO.output(BLUE_PIN, b)


def send_data_to_server(payload):
    try:
        response = requests.post(SERVER_URL, json=payload, timeout=5)
        if response.status_code == 200:
            print(f"Дані відправлені успішно [{payload['timestamp']}]")
            return True
        else:
            print(f"Помилка сервера: {response.status_code}")
            return False
    except Exception as e:
        print(f"Помилка зв'язку: {e}")
        return False


def read_sensors():
    try:
        humi, temp = Adafruit_DHT.read_retry(DHT_SENSOR, DHT_PIN)
        data = bus.read_i2c_block_data(BH1750_ADDR, 0x10)
        lux = round((data[1] + (data[0] << 8)) / 1.2, 2)
        soil_wet = GPIO.input(SOIL_PIN) == GPIO.LOW
        return temp, humi, lux, soil_wet
    except:
        return None, None, None, None


def beep(duration):
    """Функція для активного пищання"""
    buzzer_pwm.start(50)
    time.sleep(duration)
    buzzer_pwm.stop()


try:
    print(f"Моніторинг запущено. Локація: {LATITUDE}, {LONGITUDE}")
    while True:
        temp, humi, lux, soil_wet = read_sensors()

        now = datetime.now()
        timestamp_str = now.strftime("%Y-%m-%d %H:%M:%S")

        data_to_send = {
            "timestamp": datetime.now().isoformat(),
            "location": f"{LATITUDE},{LONGITUDE}",
            "temperature": str(temp) if temp is not None else "0",
            "humidity": str(humi) if humi is not None else "0",
            "light": lux if lux is not None else 0,
            "soilStatus": "Wet" if soil_wet else "Dry",
            "ventilation": "STANDBY",
            "watering": "STANDBY",
            "window": "CLOSED",
            "phytolamp": "OFF",
            "status": "NORMAL"
        }

        emergency = False
        error_msg = ""

        if temp is None or lux is None:
            emergency = True
            error_msg = "Sensor error"
        else:
            # Сценарій 1: Спека
            if temp > 28:
                set_leds(1, 0, 0)
                data_to_send["ventilation"] = "ACTIVE (ON)"
                data_to_send["status"] = "HEAT"

            # Сценарій 2: Посуха (Грунт Dry АБО вологість повітря < 40)
            elif not soil_wet or (humi is not None and humi < 40):
                set_leds(0, 1, 1)
                data_to_send["watering"] = "ACTIVE (ON)"
                data_to_send["window"] = "OPEN"
                data_to_send["status"] = "DROUGHT"

            # Сценарій 3: Брак світла
            elif lux < 1000:
                set_leds(1, 1, 0)
                data_to_send["phytolamp"] = "ON"
                data_to_send["status"] = "LOW LIGHT"

            # Сценарій 4: Норма
            elif 20 <= temp <= 25 and soil_wet and lux >= 1000:
                set_leds(0, 0, 0)
                data_to_send["status"] = "NORMAL"

            else:
                set_leds(0, 0, 0)

        if not emergency:
            if not send_data_to_server(data_to_send):
                emergency = True
                error_msg = "API Connection error"

        # Сценарій 5: Аварія
        if emergency:
            print(f"!!! АВАРІЯ: {error_msg} !!!")
            for _ in range(3):
                set_leds(1, 0, 0)
                beep(0.2)
                set_leds(0, 0, 0)
                time.sleep(0.2)

        time.sleep(5)

except KeyboardInterrupt:
    print("\nЗавершення роботи...")
finally:
    buzzer_pwm.stop()
    GPIO.cleanup()

/*
 * Monitor de Temperatura e Umidade — Arduino Uno + DHT11
 * 
 * Conexões do DHT11:
 *   - VCC  → 5V do Arduino
 *   - GND  → GND do Arduino
 *   - DATA → Pino digital 2
 * 
 * Biblioteca necessária: "DHT sensor library" by Adafruit
 *   (Instale pelo Arduino IDE: Sketch > Incluir Biblioteca > Gerenciar Bibliotecas > "DHT sensor library")
 * 
 * Os dados são enviados pela Serial em formato JSON a cada 2 segundos:
 *   {"temperatura": 25.30, "umidade": 60.10}
 */

#include <DHT.h>

#define DHTPIN 2        // Pino digital conectado ao sensor DHT11
#define DHTTYPE DHT11   // Tipo do sensor (DHT11, DHT22, etc.)

DHT dht(DHTPIN, DHTTYPE);

void setup() {
  Serial.begin(9600);
  dht.begin();
  
  // Aguarda o sensor estabilizar
  delay(2000);
  Serial.println("{\"status\": \"online\"}");
}

void loop() {
  // Lê umidade e temperatura
  float umidade = dht.readHumidity();
  float temperatura = dht.readTemperature(); // Celsius

  // Verifica se a leitura falhou
  if (isnan(umidade) || isnan(temperatura)) {
    Serial.println("{\"erro\": \"Falha na leitura do sensor\"}");
    delay(2000);
    return;
  }

  // Envia dados em formato JSON
  Serial.print("{\"temperatura\": ");
  Serial.print(temperatura, 2);
  Serial.print(", \"umidade\": ");
  Serial.print(umidade, 2);
  Serial.println("}");

  // Aguarda 2 segundos antes da próxima leitura
  delay(2000);
}

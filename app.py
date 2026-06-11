"""
Backend Flask — Monitor IoT de Temperatura e Umidade
Lê dados do Arduino via serial e expõe via API REST + Server-Sent Events (SSE)
"""

import sys
import io
import json
import time
import socket
import random
import threading
from datetime import datetime
from collections import deque

from flask import Flask, render_template, jsonify, Response
import serial
import serial.tools.list_ports


def obter_ip_local():
    """Descobre o IP local da máquina na rede WiFi."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

# ── Configuração ──────────────────────────────────────────────────────────────
app = Flask(__name__)

BAUD_RATE = 9600
MAX_HISTORICO = 500          # Máximo de leituras armazenadas em memória
INTERVALO_SIMULACAO = 2      # Segundos entre leituras simuladas

# ── Estado Global ─────────────────────────────────────────────────────────────
historico = deque(maxlen=MAX_HISTORICO)
leitura_atual = {"temperatura": None, "umidade": None, "timestamp": None}
conexao_status = {"conectado": False, "porta": None, "modo": "desconectado"}
lock = threading.Lock()

# ── Detecção de Porta Serial ──────────────────────────────────────────────────
def encontrar_arduino():
    """Tenta encontrar a porta serial do Arduino automaticamente."""
    portas = serial.tools.list_ports.comports()
    for porta in portas:
        desc = (porta.description or "").lower()
        hwid = (porta.hwid or "").lower()
        # Procura por identificadores comuns do Arduino
        if any(palavra in desc for palavra in ["arduino", "ch340", "cp210", "usb serial", "usb-serial"]):
            return porta.device
        if "2341" in hwid or "1a86" in hwid:  # VID do Arduino e CH340
            return porta.device
    # Se não encontrou por descrição, retorna a primeira porta disponível
    if portas:
        return portas[0].device
    return None


# ── Leitura Serial (Thread em Background) ────────────────────────────────────
def thread_leitura_serial():
    """Thread que lê continuamente os dados do Arduino pela porta serial."""
    global leitura_atual, conexao_status

    porta = encontrar_arduino()

    if porta is None:
        print("[AVISO] Arduino nao encontrado. Iniciando em MODO SIMULACAO...")
        with lock:
            conexao_status = {"conectado": False, "porta": None, "modo": "simulação"}
        thread_simulacao()
        return

    print(f"[OK] Arduino encontrado na porta {porta}")

    while True:
        try:
            with serial.Serial(porta, BAUD_RATE, timeout=5) as ser:
                with lock:
                    conexao_status = {"conectado": True, "porta": porta, "modo": "serial"}
                print(f"[SERIAL] Conectado a porta {porta} (Baud: {BAUD_RATE})")

                # Aguarda o Arduino inicializar
                time.sleep(2)

                while True:
                    linha = ser.readline().decode("utf-8", errors="ignore").strip()
                    if not linha:
                        continue

                    try:
                        dados = json.loads(linha)
                    except json.JSONDecodeError:
                        print(f"[AVISO] Dado invalido recebido: {linha}")
                        continue

                    # Ignora mensagens de status
                    if "status" in dados or "erro" in dados:
                        print(f"[INFO] Arduino: {linha}")
                        continue

                    temperatura = dados.get("temperatura")
                    umidade = dados.get("umidade")

                    if temperatura is not None and umidade is not None:
                        agora = datetime.now().strftime("%H:%M:%S")
                        registro = {
                            "temperatura": round(temperatura, 2),
                            "umidade": round(umidade, 2),
                            "timestamp": agora,
                        }
                        with lock:
                            leitura_atual.update(registro)
                            historico.append(registro)
                        print(f"[DADOS] {agora} | Temp: {temperatura:.1f}C | Umidade: {umidade:.1f}%")

        except serial.SerialException as e:
            print(f"[ERRO] Erro na serial: {e}")
            with lock:
                conexao_status = {"conectado": False, "porta": porta, "modo": "desconectado"}
            time.sleep(5)  # Tenta reconectar após 5 segundos


# ── Modo Simulação ────────────────────────────────────────────────────────────
def thread_simulacao():
    """Gera dados simulados quando o Arduino não está conectado."""
    global leitura_atual
    print("[SIM] Modo simulacao ativo - gerando dados ficticios...")

    temp_base = 24.0
    umid_base = 55.0

    while True:
        # Simula variações realistas
        temp_base += random.uniform(-0.5, 0.5)
        temp_base = max(15.0, min(40.0, temp_base))  # Limita entre 15°C e 40°C

        umid_base += random.uniform(-1.0, 1.0)
        umid_base = max(20.0, min(90.0, umid_base))  # Limita entre 20% e 90%

        agora = datetime.now().strftime("%H:%M:%S")
        registro = {
            "temperatura": round(temp_base, 2),
            "umidade": round(umid_base, 2),
            "timestamp": agora,
        }

        with lock:
            leitura_atual.update(registro)
            historico.append(registro)

        time.sleep(INTERVALO_SIMULACAO)


# ── Rotas da API ──────────────────────────────────────────────────────────────

@app.route("/")
def index():
    """Serve o dashboard HTML."""
    return render_template("index.html")


@app.route("/api/temperatura")
def api_temperatura():
    """Retorna a leitura mais recente."""
    with lock:
        return jsonify({**leitura_atual, **conexao_status})


@app.route("/api/historico")
def api_historico():
    """Retorna as últimas leituras com timestamps."""
    with lock:
        return jsonify(list(historico)[-100:])


@app.route("/api/info")
def api_info():
    """Retorna informações da rede e conexão para o dashboard."""
    ip = obter_ip_local()
    with lock:
        status = dict(conexao_status)
    return jsonify({
        "ip": ip,
        "porta_http": 5000,
        "url_acesso": f"http://{ip}:5000",
        **status,
    })


@app.route("/stream")
def stream():
    """Server-Sent Events (SSE) para atualização em tempo real."""
    def gerar_eventos():
        ultima_leitura = None
        while True:
            with lock:
                dados = dict(leitura_atual)
                status = dict(conexao_status)

            if dados.get("timestamp") != ultima_leitura:
                ultima_leitura = dados.get("timestamp")
                payload = {**dados, **status}
                yield f"data: {json.dumps(payload)}\n\n"

            time.sleep(0.5)

    return Response(
        gerar_eventos(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# ── Inicialização ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Inicia a thread de leitura serial em background
    t = threading.Thread(target=thread_leitura_serial, daemon=True)
    t.start()

    ip_local = obter_ip_local()
    print("")
    print("=" * 55)
    print("  IoT Monitor - Dashboard de Temperatura & Umidade")
    print("=" * 55)
    print(f"  PC (localhost):  http://localhost:5000")
    print(f"  Celular (WiFi):  http://{ip_local}:5000")
    print("=" * 55)
    print("  Conecte o celular na mesma rede WiFi do PC")
    print("  e abra o endereco acima no navegador do celular!")
    print("=" * 55)
    print("")

    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
